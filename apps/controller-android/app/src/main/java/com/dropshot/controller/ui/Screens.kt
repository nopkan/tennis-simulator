package com.dropshot.controller.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.dropshot.controller.Catalog
import com.dropshot.controller.ControllerViewModel
import com.dropshot.controller.ControllerViewModel.Stage
import com.dropshot.controller.GameInfo

@Composable
fun ControllerApp(vm: ControllerViewModel) {
    val state by vm.state.collectAsStateWithLifecycle()
    val s by vm.catalog.collectAsStateWithLifecycle()
    val snackbar = remember { SnackbarHostState() }
    LaunchedEffect(Unit) { vm.messages.collect { snackbar.showSnackbar(it) } }

    Scaffold(containerColor = Palette.Background, snackbarHost = { SnackbarHost(snackbar) }) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding),
        ) {
            val game = state.games.firstOrNull { it.id == state.activeGame }.takeIf { state.stage == Stage.Main }
            TopBar(state, game, s, vm)
            if (state.stage == Stage.Main && !state.online) {
                Row(
                    Modifier
                        .fillMaxWidth()
                        .background(Palette.Amber.copy(alpha = 0.2f))
                        .padding(horizontal = 20.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Label(s.t("common.offline"), Modifier.weight(1f), color = Palette.Amber, bold = true)
                    TextButton(onClick = vm::changePc) { Label(s.t("connect.change_pc"), color = Palette.Text) }
                }
            }
            Box(
                Modifier
                    .weight(1f)
                    .fillMaxWidth(),
            ) {
                when (state.stage) {
                    Stage.Connect -> ConnectScreen(state, s, vm)
                    Stage.Pair -> PairScreen(state, s, vm)
                    Stage.Main -> when {
                        !state.loaded -> Centered { CircularProgressIndicator(color = Palette.Lime) }
                        game != null -> GameScreen(game, state, s, vm)
                        else -> HomeScreen(state, s, vm)
                    }
                }
                state.startingGame?.let { id ->
                    Box(
                        Modifier
                            .fillMaxSize()
                            .background(Palette.Background.copy(alpha = 0.8f))
                            .clickable(enabled = true, onClick = {}),
                        contentAlignment = Alignment.Center,
                    ) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            CircularProgressIndicator(color = Palette.Lime)
                            Gap(16.dp)
                            Label(s.t("controller.starting", "game" to gameName(id, state.games, s)), size = 22.sp, bold = true)
                        }
                    }
                }
            }
        }
    }
}

private fun gameName(id: String, games: List<GameInfo>, s: Catalog): String {
    val key = "game.$id.name"
    return if (s.has(key)) s.t(key) else games.firstOrNull { it.id == id }?.name ?: id
}

@Composable
private fun Centered(content: @Composable () -> Unit) {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { content() }
}

@Composable
private fun TopBar(state: ControllerViewModel.State, game: GameInfo?, s: Catalog, vm: ControllerViewModel) {
    Row(
        Modifier
            .fillMaxWidth()
            .background(Palette.Panel)
            .padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (game != null) {
            OutlinedButton(onClick = { vm.goHome() }) { Label("◀  ${s.t("common.home")}", bold = true) }
            Label(gameName(game.id, state.games, s), Modifier.weight(1f), size = 22.sp, bold = true, maxLines = 1)
        } else {
            Label(s.t("app.name").uppercase(), Modifier.weight(1f), size = 22.sp, bold = true, color = Palette.Lime, maxLines = 1)
        }
        val machine = state.machine
        if (state.stage == Stage.Main) {
            if (machine?.running == true) {
                // STOP is reachable from every screen while the machine feeds
                BigButton(s.t("machine.stop"), Palette.Red, Color.White, height = 44.dp, textSize = 16.sp) { vm.stop() }
            }
            MachineChip(machine, s)
        }
        LanguageSwitch(state.languages, s.language, s, vm::setLanguage)
    }
}

// ---------------------------------------------------------------------- find the PC + pair

@Composable
private fun FormColumn(content: @Composable () -> Unit) {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        Column(
            Modifier
                .widthIn(max = 620.dp)
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(28.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) { content() }
    }
}

@Composable
private fun ConnectScreen(state: ControllerViewModel.State, s: Catalog, vm: ControllerViewModel) {
    var address by remember { mutableStateOf(state.host?.let { "$it:${state.port}" } ?: "") }
    FormColumn {
        Label(s.t("connect.title"), size = 30.sp, bold = true)
        when {
            state.scanning -> Row(verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(Modifier.size(24.dp), color = Palette.Lime, strokeWidth = 3.dp)
                HGap(12.dp)
                Label(s.t("connect.searching"), color = Palette.Muted)
            }
            state.scanned && state.found.isEmpty() -> Label(s.t("connect.none"), color = Palette.Muted)
        }
        if (state.found.isNotEmpty()) {
            Label(s.t("connect.found"), size = 14.sp, color = Palette.Muted, bold = true)
            for (pc in state.found) {
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(14.dp))
                        .background(Palette.Panel)
                        .clickable(enabled = !state.busy) { vm.choose(pc.host, pc.port) }
                        .padding(18.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Label(pc.name, size = 19.sp, bold = true)
                        Label("${pc.host}:${pc.port}", size = 14.sp, color = Palette.Muted)
                    }
                    Label("▶", size = 22.sp, color = Palette.Lime)
                }
            }
        }
        OutlinedButton(onClick = vm::scan, enabled = !state.scanning) { Label(s.t("connect.search_again")) }
        Gap(8.dp)
        OutlinedTextField(
            value = address,
            onValueChange = { address = it },
            label = { Label(s.t("connect.address"), color = Palette.Muted) },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
            modifier = Modifier.fillMaxWidth(),
        )
        BigButton(
            s.t("connect.connect"),
            Palette.Lime,
            Palette.Background,
            Modifier.fillMaxWidth(),
            enabled = !state.busy && address.isNotBlank(),
        ) { vm.chooseTyped(address) }
        state.error?.let { Label(it, color = Palette.Red, bold = true) }
        if (state.busy) CircularProgressIndicator(color = Palette.Lime)
    }
}

@Composable
private fun PairScreen(state: ControllerViewModel.State, s: Catalog, vm: ControllerViewModel) {
    var pin by remember(state.pinPrefill) { mutableStateOf(state.pinPrefill) }
    var name by remember { mutableStateOf(vm.defaultDeviceName()) }
    FormColumn {
        Label(s.t("pair.title"), size = 30.sp, bold = true)
        Label(s.t("pair.prompt"), color = Palette.Muted)
        Label("${state.pcName ?: state.host}  ·  ${state.host}:${state.port}", size = 14.sp, color = Palette.Muted)
        OutlinedTextField(
            value = pin,
            onValueChange = { pin = it.filter(Char::isDigit).take(6) },
            label = { Label(s.t("pair.pin"), color = Palette.Muted) },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
            textStyle = androidx.compose.ui.text.TextStyle(fontSize = 30.sp, color = Palette.Text),
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = name,
            onValueChange = { name = it.take(40) },
            label = { Label(s.t("pair.name"), color = Palette.Muted) },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        BigButton(
            s.t("pair.button"),
            Palette.Lime,
            Palette.Background,
            Modifier.fillMaxWidth(),
            enabled = pin.length == 6 && !state.busy,
        ) { vm.pair(pin, name) }
        state.error?.let { Label(it, color = Palette.Red, bold = true) }
        if (state.busy) CircularProgressIndicator(color = Palette.Lime)
        TextButton(onClick = vm::changePc) { Label(s.t("connect.change_pc"), color = Palette.Muted) }
    }
}

// ---------------------------------------------------------------------- home: pick a game

@Composable
private fun HomeScreen(state: ControllerViewModel.State, s: Catalog, vm: ControllerViewModel) {
    Column(
        Modifier
            .fillMaxSize()
            .padding(24.dp),
    ) {
        Label(s.t("home.title"), size = 30.sp, bold = true)
        Gap(18.dp)
        if (state.games.isEmpty()) Label(s.t("home.no_games"), color = Palette.Muted)
        LazyVerticalGrid(
            columns = GridCells.Adaptive(minSize = 300.dp),
            horizontalArrangement = Arrangement.spacedBy(20.dp),
            verticalArrangement = Arrangement.spacedBy(20.dp),
        ) {
            items(state.games, key = { it.id }) { game -> GameTile(game, state, s, vm) }
        }
    }
}

@Composable
private fun GameTile(game: GameInfo, state: ControllerViewModel.State, s: Catalog, vm: ControllerViewModel) {
    val picture by produceState<ImageBitmap?>(null, game.tile) { value = game.tile?.let { vm.image(it) } }
    Column(
        Modifier
            .clip(RoundedCornerShape(18.dp))
            .background(Palette.Panel)
            .clickable(enabled = state.startingGame == null) { vm.startGame(game.id) },
    ) {
        Box(
            Modifier
                .fillMaxWidth()
                .aspectRatio(16f / 9f)
                .background(Palette.Panel2),
        ) {
            picture?.let { Image(it, contentDescription = null, modifier = Modifier.fillMaxSize(), contentScale = ContentScale.Crop) }
            Box(
                Modifier
                    .fillMaxSize()
                    .background(Brush.verticalGradient(listOf(Color.Transparent, Palette.Background.copy(alpha = 0.85f)))),
            )
            Label(
                gameName(game.id, state.games, s),
                Modifier
                    .align(Alignment.BottomStart)
                    .padding(16.dp),
                size = 26.sp,
                bold = true,
                color = Color.White,
            )
        }
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            val desc = "game.${game.id}.description"
            if (s.has(desc)) Label(s.t(desc), size = 15.sp, color = Palette.Muted, maxLines = 3)
            BigButton("▶  ${s.t("home.play")}", Palette.Lime, Palette.Background, Modifier.fillMaxWidth(), height = 52.dp, textSize = 18.sp) {
                vm.startGame(game.id)
            }
        }
    }
}

// ---------------------------------------------------------------------- the active game: controls only

@Composable
private fun GameScreen(game: GameInfo, state: ControllerViewModel.State, s: Catalog, vm: ControllerViewModel) {
    val panel = rememberPanelState(state.machine)
    val controls = game.controls
    BoxWithConstraints(Modifier.fillMaxSize()) {
        if (maxWidth >= 840.dp) {
            Row(
                Modifier
                    .fillMaxSize()
                    .padding(16.dp),
                horizontalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                Column(
                    Modifier
                        .weight(1.1f)
                        .fillMaxHeight()
                        .verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(16.dp),
                ) {
                    if (controls.machinePanel) MachineMain(state.machine, panel, s, vm)
                    else GameButtons(game, state, s, vm)
                }
                Column(
                    Modifier
                        .weight(1f)
                        .fillMaxHeight()
                        .verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(16.dp),
                ) {
                    if (controls.machinePanel) {
                        MachineLevels(state.machine, panel, s, vm)
                        GameButtons(game, state, s, vm)
                    }
                    Label(s.t("controller.on_projector"), size = 14.sp, color = Palette.Muted)
                }
            }
        } else {
            Column(
                Modifier
                    .fillMaxSize()
                    .verticalScroll(rememberScrollState())
                    .padding(14.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                if (controls.machinePanel) {
                    MachineMain(state.machine, panel, s, vm)
                    MachineLevels(state.machine, panel, s, vm)
                }
                GameButtons(game, state, s, vm)
                Label(s.t("controller.on_projector"), size = 14.sp, color = Palette.Muted)
            }
        }
    }
}

/** Demo shot (no cameras yet) and the buttons the game declared in game.yaml. */
@Composable
private fun GameButtons(game: GameInfo, state: ControllerViewModel.State, s: Catalog, vm: ControllerViewModel) {
    var confirm by remember { mutableStateOf<String?>(null) }
    val demo = game.controls.demoShot && state.syntheticVision
    if (!demo && game.controls.actions.isEmpty()) return
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(Palette.Panel)
            .padding(18.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (demo) {
            BigButton(s.t("vision.demo_shot"), Palette.Lime, Palette.Background, Modifier.fillMaxWidth(), height = 56.dp, textSize = 19.sp) {
                vm.gameAction(game.id, "demo_shot")
            }
            Label(s.t("vision.synthetic_note"), size = 13.sp, color = Palette.Muted)
        }
        for (action in game.controls.actions) {
            BigButton(s.t(action.labelKey), Palette.Panel2, Palette.Text, Modifier.fillMaxWidth(), height = 52.dp, textSize = 17.sp) {
                if (action.confirm) {
                    confirm = action.id
                } else {
                    vm.gameAction(game.id, action.id)
                }
            }
        }
    }
    confirm?.let { id ->
        val action = game.controls.actions.firstOrNull { it.id == id }
        ConfirmDialog(
            title = action?.let { s.t(it.labelKey) } ?: id,
            text = s.t("controller.confirm_text"),
            s = s,
            onConfirm = { vm.gameAction(game.id, id) },
            onDismiss = { confirm = null },
        )
    }
}
