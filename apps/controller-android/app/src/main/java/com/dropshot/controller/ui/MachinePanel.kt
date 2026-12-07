package com.dropshot.controller.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.dropshot.controller.Catalog
import com.dropshot.controller.ControllerViewModel
import com.dropshot.controller.MachineSpec
import com.dropshot.controller.MachineStatus
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

/**
 * The PUSUN controls, laid out like the vendor app (V9 screen): mode row, DIR pad, START / STOP,
 * and Freq / Speed / Spin with -/+ steppers. Every press is a call to the PC, which applies the
 * machine service's safety checks; nothing here talks to the machine directly.
 */
class PanelState {
    var frequency by mutableIntStateOf(5)
    var speed by mutableIntStateOf(7)
    var spin by mutableIntStateOf(0)
    var h by mutableIntStateOf(MachineSpec.LR_HOME)
    var v by mutableIntStateOf(MachineSpec.UD_HOME)
    var dragging by mutableStateOf<String?>(null)
    var aiming by mutableStateOf(false)

    /** Follow the machine, except for a control the player is touching right now. */
    fun follow(m: MachineStatus?) {
        val st = m?.settings ?: return
        if (dragging != "freq") st["frequency_level"]?.let { frequency = it }
        if (dragging != "speed") st["speed_level"]?.let { speed = it }
        if (dragging != "spin") st["spin"]?.let { spin = it }
        if (!aiming) {
            st["aim_lr"]?.let { h = MachineSpec.lrIndex(it) }
            st["aim_ud"]?.let { v = MachineSpec.udIndex(it) }
        }
    }
}

@Composable
fun rememberPanelState(machine: MachineStatus?): PanelState {
    val panel = remember { PanelState() }
    LaunchedEffect(machine) { panel.follow(machine) }
    return panel
}

@Composable
private fun Card(content: @Composable () -> Unit) {
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(Palette.Panel)
            .padding(18.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) { content() }
}

/** Header, fault, modes, DIR pad and START / STOP / ARM. */
@Composable
fun MachineMain(machine: MachineStatus?, panel: PanelState, s: Catalog, vm: ControllerViewModel) {
    var askArm by remember { mutableStateOf<(() -> Unit)?>(null) }
    val connected = machine?.connected == true
    val fault = machine?.fault

    Card {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Label(s.t("machine.title"), size = 20.sp, bold = true)
            MachineChip(machine, s)
            if (machine?.backend == "simulated") Label(s.t("machine.simulated"), size = 13.sp, color = Palette.Muted, maxLines = 1)
            Box(Modifier.weight(1f))
            machine?.batteryRaw?.let { Battery(MachineSpec.batteryBars(it)) }
            if (machine != null && !connected) {
                OutlinedButton(onClick = { vm.machine("connect") }) { Label(s.t("machine.connect"), bold = true) }
            }
        }

        if (fault != null) {
            Row(
                Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(Palette.Red.copy(alpha = 0.18f))
                    .padding(12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                val key = "machine.fault.${fault.code}"
                Label(if (s.has(key)) s.t(key) else fault.text, Modifier.weight(1f), color = Palette.Red, bold = true)
                OutlinedButton(onClick = { vm.machine("clear-fault") }) { Label(s.t("machine.clear_fault")) }
            }
        }

        // modes: only Fixed until the drill upload is bench-tested
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for (mode in MachineSpec.MODES) {
                val on = mode == MachineSpec.ENABLED_MODE
                Box(
                    Modifier
                        .clip(RoundedCornerShape(10.dp))
                        .background(if (on) Palette.Lime else Palette.Panel2)
                        .clickable { if (!on) vm.say(s.t("machine.mode_unavailable")) }
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                ) {
                    Label(
                        s.t("machine.mode.$mode"),
                        size = 15.sp,
                        bold = on,
                        color = if (on) Palette.Background else Palette.Muted.copy(alpha = 0.7f),
                        maxLines = 1,
                    )
                }
            }
        }

        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(22.dp)) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Label(s.t("machine.dir"), size = 14.sp, color = Palette.Muted, bold = true)
                DirPad(panel, vm)
                Label("${s.t("machine.h_angle")} ${panel.h}   ${s.t("machine.v_angle")} ${panel.v}", size = 13.sp, color = Palette.Muted)
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                BigButton(
                    s.t("machine.start"),
                    Palette.Green,
                    Color.White,
                    Modifier.fillMaxWidth(),
                    enabled = connected && fault == null && !machine.running,   // connected => machine != null
                    height = 76.dp,
                    textSize = 26.sp,
                ) {
                    if (machine?.armed == true) {
                        vm.command("start")
                    } else {
                        askArm = { vm.armAndStart() }   // ARM needs a human confirm first
                    }
                }
                BigButton(s.t("machine.stop"), Palette.Red, Color.White, Modifier.fillMaxWidth(), height = 76.dp, textSize = 26.sp) {
                    vm.stop()   // always allowed
                }
                val armed = machine?.armed == true
                BigButton(
                    if (armed) "${s.t("machine.armed")} · ${s.t("machine.disarm")}" else s.t("machine.arm"),
                    if (armed) Palette.Lime else Palette.Panel2,
                    if (armed) Palette.Background else Palette.Text,
                    Modifier.fillMaxWidth(),
                    enabled = connected,
                    height = 52.dp,
                    textSize = 17.sp,
                ) {
                    if (armed) {
                        vm.machine("disarm")
                    } else {
                        askArm = { vm.machine("arm") }
                    }
                }
            }
        }
    }

    askArm?.let { action ->
        ConfirmDialog(
            s.t("machine.arm_confirm_title"),
            s.t("machine.arm_confirm_text"),
            s,
            onConfirm = action,
            onDismiss = { askArm = null },
        )
    }
}

@Composable
private fun DirPad(panel: PanelState, vm: ControllerViewModel) {
    fun nudge(dx: Int, dy: Int) {
        panel.h = (panel.h + dx).coerceIn(0, MachineSpec.LR_STEPS)
        panel.v = (panel.v + dy).coerceIn(0, MachineSpec.UD_STEPS)
        vm.aim(panel.h, panel.v)
    }
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        DirKey("▲", panel) { nudge(0, 1) }
        Row {
            DirKey("◀", panel) { nudge(-1, 0) }
            Box(
                Modifier
                    .padding(4.dp)
                    .size(68.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(Palette.Line)
                    .clickable {
                        panel.h = MachineSpec.LR_HOME
                        panel.v = MachineSpec.UD_HOME
                        vm.aim(panel.h, panel.v)
                    },
                contentAlignment = Alignment.Center,
            ) { Label("●", size = 22.sp, color = Palette.Lime) }
            DirKey("▶", panel) { nudge(1, 0) }
        }
        DirKey("▼", panel) { nudge(0, -1) }
    }
}

/** Press = one step; hold = repeat (like the vendor app). */
@Composable
private fun DirKey(glyph: String, panel: PanelState, step: () -> Unit) {
    Box(
        Modifier
            .padding(4.dp)
            .size(68.dp)
            .clip(RoundedCornerShape(14.dp))
            .background(Palette.Panel2)
            .pointerInput(glyph) {
                detectTapGestures(onPress = {
                    coroutineScope {
                        panel.aiming = true
                        val repeat = launch {
                            step()
                            delay(400)
                            while (isActive) {
                                step()
                                delay(160)
                            }
                        }
                        tryAwaitRelease()
                        repeat.cancel()
                        panel.aiming = false
                    }
                })
            },
        contentAlignment = Alignment.Center,
    ) { Label(glyph, size = 26.sp, color = Palette.Text) }
}

/** Freq / Speed / Spin. */
@Composable
fun MachineLevels(machine: MachineStatus?, panel: PanelState, s: Catalog, vm: ControllerViewModel) {
    val enabled = machine?.connected == true
    Card {
        LevelRow(
            s.t("machine.freq"), panel.frequency, MachineSpec.FREQUENCY, "${panel.frequency}", enabled,
            onDrag = { panel.dragging = "freq"; panel.frequency = it },
            onCommit = { panel.dragging = null; vm.command("set_frequency", "level" to panel.frequency) },
        )
        LevelRow(
            s.t("machine.speed"), panel.speed, MachineSpec.SPEED,
            "${MachineSpec.speedKph(panel.speed)} ${s.t("common.kmh")}", enabled,
            onDrag = { panel.dragging = "speed"; panel.speed = it },
            onCommit = { panel.dragging = null; vm.command("set_speed", "level" to panel.speed) },
        )
        val spinText = when {
            panel.spin == 0 -> "0"
            panel.spin < 0 -> "${s.t("machine.backspin")} ${-panel.spin}"
            else -> "${s.t("machine.topspin")} ${panel.spin}"
        }
        LevelRow(
            s.t("machine.spin"), panel.spin, MachineSpec.SPIN, spinText, enabled,
            onDrag = { panel.dragging = "spin"; panel.spin = it },
            onCommit = { panel.dragging = null; vm.command("set_spin", "spin" to panel.spin) },
        )
        Row(Modifier.fillMaxWidth()) {
            Label("◀ ${s.t("machine.backspin")}", Modifier.weight(1f), size = 13.sp, color = Palette.Muted)
            Label("${s.t("machine.topspin")} ▶", size = 13.sp, color = Palette.Muted)
        }
    }
}

@Composable
private fun LevelRow(
    label: String,
    value: Int,
    range: IntRange,
    valueText: String,
    enabled: Boolean,
    onDrag: (Int) -> Unit,
    onCommit: () -> Unit,
) {
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Label(label, Modifier.weight(1f), size = 17.sp, bold = true)
            Label(valueText, size = 17.sp, color = Palette.Lime, bold = true, align = TextAlign.End)
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            StepKey("−", enabled && value > range.first) { onDrag(value - 1); onCommit() }
            Slider(
                value = value.toFloat(),
                onValueChange = { onDrag(it.roundToInt()) },
                onValueChangeFinished = onCommit,
                valueRange = range.first.toFloat()..range.last.toFloat(),
                steps = range.last - range.first - 1,
                enabled = enabled,
                modifier = Modifier
                    .weight(1f)
                    .padding(horizontal = 8.dp),
                colors = SliderDefaults.colors(
                    thumbColor = Palette.Lime,
                    activeTrackColor = Palette.Lime,
                    inactiveTrackColor = Palette.Line,
                    activeTickColor = Palette.Background.copy(alpha = 0.4f),
                    inactiveTickColor = Palette.Muted.copy(alpha = 0.4f),
                ),
            )
            StepKey("+", enabled && value < range.last) { onDrag(value + 1); onCommit() }
        }
    }
}

@Composable
private fun StepKey(glyph: String, enabled: Boolean, onClick: () -> Unit) {
    Box(
        Modifier
            .size(52.dp)
            .clip(RoundedCornerShape(12.dp))
            .background(if (enabled) Palette.Panel2 else Palette.Panel2.copy(alpha = 0.4f))
            .clickable(enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { Label(glyph, size = 26.sp, color = if (enabled) Palette.Text else Palette.Muted, bold = true) }
}
