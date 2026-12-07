package com.dropshot.controller.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.dropshot.controller.Catalog
import com.dropshot.controller.MachineStatus

/** Same palette as the projector (platform/unity/com.dropshot.core/Runtime/UiKit.cs). */
object Palette {
    val Background = Color(0xFF0B0F14)
    val Panel = Color(0xFF151B23)
    val Panel2 = Color(0xFF1C2632)
    val Line = Color(0xFF2A3442)
    val Text = Color(0xFFEEF2F6)
    val Muted = Color(0xFF8A97A8)
    val Lime = Color(0xFFC6F432)
    val Green = Color(0xFF2FA84F)
    val Red = Color(0xFFFF4D5E)
    val Amber = Color(0xFFFFB020)
}

@Composable
fun DropShotTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = darkColorScheme(
            primary = Palette.Lime,
            onPrimary = Palette.Background,
            secondary = Palette.Panel2,
            onSecondary = Palette.Text,
            background = Palette.Background,
            onBackground = Palette.Text,
            surface = Palette.Panel,
            onSurface = Palette.Text,
            surfaceVariant = Palette.Panel2,
            onSurfaceVariant = Palette.Muted,
            error = Palette.Red,
            outline = Palette.Line,
        ),
        content = content,
    )
}

@Composable
fun Label(
    text: String,
    modifier: Modifier = Modifier,
    size: TextUnit = 16.sp,
    color: Color = Palette.Text,
    bold: Boolean = false,
    align: TextAlign? = null,
    maxLines: Int = Int.MAX_VALUE,
) {
    Text(
        text,
        modifier = modifier,
        color = color,
        fontSize = size,
        fontWeight = if (bold) FontWeight.Bold else FontWeight.Normal,
        textAlign = align,
        maxLines = maxLines,
    )
}

@Composable
fun Pill(text: String, background: Color, foreground: Color = Palette.Background) {
    Box(
        Modifier
            .clip(RoundedCornerShape(50))
            .background(background)
            .padding(horizontal = 12.dp, vertical = 5.dp),
    ) {
        Label(text, size = 14.sp, color = foreground, bold = true, maxLines = 1)
    }
}

/** Big touch button; [height] keeps START / STOP easy to hit on a court-side tablet. */
@Composable
fun BigButton(
    text: String,
    background: Color,
    foreground: Color,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    height: Dp = 64.dp,
    textSize: TextUnit = 22.sp,
    onClick: () -> Unit,
) {
    Button(
        onClick = onClick,
        enabled = enabled,
        modifier = modifier.heightIn(min = height),
        shape = RoundedCornerShape(16.dp),
        colors = ButtonDefaults.buttonColors(
            containerColor = background,
            contentColor = foreground,
            disabledContainerColor = background.copy(alpha = 0.25f),
            disabledContentColor = foreground.copy(alpha = 0.5f),
        ),
        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 10.dp),
    ) {
        Label(text, size = textSize, color = Color.Unspecified, bold = true, align = TextAlign.Center)
    }
}

@Composable
fun ConfirmDialog(title: String, text: String, s: Catalog, onConfirm: () -> Unit, onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Label(title, size = 22.sp, bold = true) },
        text = { Label(text, size = 17.sp, color = Palette.Muted) },
        confirmButton = {
            Button(
                onClick = { onDismiss(); onConfirm() },
                colors = ButtonDefaults.buttonColors(containerColor = Palette.Lime, contentColor = Palette.Background),
            ) { Label(s.t("common.confirm"), bold = true, color = Color.Unspecified) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Label(s.t("common.cancel"), color = Palette.Muted) } },
        containerColor = Palette.Panel,
    )
}

/** EN / ไทย / 中文: names come from the catalog (lang.*), shown in their own script. */
@Composable
fun LanguageSwitch(languages: List<String>, current: String, s: Catalog, onPick: (String) -> Unit) {
    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        for (code in languages) {
            val active = code == current
            Box(
                Modifier
                    .clip(RoundedCornerShape(10.dp))
                    .background(if (active) Palette.Lime else Palette.Panel2)
                    .clickable { onPick(code) }
                    .padding(horizontal = 14.dp, vertical = 8.dp),
            ) {
                val name = if (s.has("lang.$code")) s.t("lang.$code") else code.uppercase()
                Label(name, size = 15.sp, bold = active, color = if (active) Palette.Background else Palette.Text, maxLines = 1)
            }
        }
    }
}

@Composable
fun MachineChip(machine: MachineStatus?, s: Catalog) {
    if (machine == null) return
    val (text, color) = when {
        machine.fault != null -> s.t("machine.fault") to Palette.Red
        machine.running -> s.t("machine.feeding") to Palette.Green
        machine.connected && machine.armed -> s.t("machine.armed") to Palette.Lime
        machine.connected -> s.t("machine.connected") to Palette.Lime.copy(alpha = 0.75f)
        else -> s.t("machine.disconnected") to Palette.Muted
    }
    Pill(text, color)
}

@Composable
fun Battery(bars: Int) {
    Row(horizontalArrangement = Arrangement.spacedBy(3.dp), verticalAlignment = Alignment.CenterVertically) {
        for (i in 0 until 4) {
            Box(
                Modifier
                    .size(width = 8.dp, height = 18.dp)
                    .clip(RoundedCornerShape(2.dp))
                    .background(if (i < bars) Palette.Lime else Color.Transparent)
                    .border(1.dp, Palette.Muted, RoundedCornerShape(2.dp)),
            )
        }
    }
}

@Composable
fun Gap(size: Dp) = Spacer(Modifier.size(size))

@Composable
fun HGap(size: Dp) = Spacer(Modifier.width(size))
