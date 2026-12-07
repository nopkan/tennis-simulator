package com.dropshot.controller

import android.app.Application
import android.content.Context
import android.net.Uri
import android.os.Build
import androidx.compose.ui.graphics.ImageBitmap
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import okhttp3.OkHttpClient
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.util.Locale
import java.util.concurrent.TimeUnit

/**
 * Everything the controller does: find the PC, pair, keep the live link (with the 1 s heartbeat the
 * PC's dead-man STOP relies on), and send the player's commands. No visuals: the projector shows
 * speed, flight, landing and stats.
 */
class ControllerViewModel(app: Application) : AndroidViewModel(app) {

    enum class Stage { Connect, Pair, Main }

    data class State(
        val stage: Stage = Stage.Connect,
        val host: String? = null,
        val port: Int = Net.DEFAULT_PORT,
        val pcName: String? = null,
        val scanning: Boolean = false,
        val scanned: Boolean = false,
        val found: List<FoundPc> = emptyList(),
        val busy: Boolean = false,
        val error: String? = null,
        val pinPrefill: String = "",
        val online: Boolean = false,
        val loaded: Boolean = false,
        val games: List<GameInfo> = emptyList(),
        val activeGame: String? = null,
        val startingGame: String? = null,
        val machine: MachineStatus? = null,
        val languages: List<String> = listOf("en", "th", "zh"),
        val syntheticVision: Boolean = true,
    )

    private val prefs = app.getSharedPreferences("dropshot", Context.MODE_PRIVATE)
    private val http = OkHttpClient.Builder()
        .connectTimeout(3, TimeUnit.SECONDS)
        .readTimeout(35, TimeUnit.SECONDS)   // machine "connect" may take a while over Bluetooth
        .build()
    private val api = Api(http)
    private val images = mutableMapOf<String, ImageBitmap>()

    private val _state = MutableStateFlow(State())
    val state: StateFlow<State> = _state.asStateFlow()
    private val _catalog = MutableStateFlow(Catalog("en", emptyMap()))
    val catalog: StateFlow<Catalog> = _catalog.asStateFlow()
    private val _messages = MutableSharedFlow<String>(extraBufferCapacity = 8)
    val messages: SharedFlow<String> = _messages

    private var socket: WebSocket? = null
    private var socketGeneration = 0
    private var paused = true
    private var connectJob: Job? = null
    private var retryJob: Job? = null
    private var heartbeatJob: Job? = null
    private var startingJob: Job? = null
    private var aimJob: Job? = null
    private var retry = 0

    init {
        val language = prefs.getString("language", null) ?: Catalog.deviceLanguage(Locale.getDefault().language)
        _catalog.value = Catalog(language, bundled(language))
        val host = prefs.getString("host", null)
        val port = prefs.getInt("port", Net.DEFAULT_PORT)
        val token = host?.let { prefs.getString(tokenKey(it, port), null) }
        when {
            host != null && token != null -> {
                api.setServer(host, port, token)
                _state.update { it.copy(stage = Stage.Main, host = host, port = port) }
            }
            host != null -> _state.update { it.copy(stage = Stage.Pair, host = host, port = port) }
            else -> scan()
        }
    }

    // ------------------------------------------------------------------ text

    fun t(key: String, vararg values: Pair<String, Any?>) = _catalog.value.t(key, *values)

    fun say(text: String) {
        _messages.tryEmit(text)
    }

    private fun bundled(language: String): Map<String, String> {
        val english = readAsset("en.json")
        return if (language == "en") english else english + readAsset("$language.json")
    }

    private fun readAsset(name: String): Map<String, String> = runCatching {
        getApplication<Application>().assets.open(name).use { Json.strings(JSONObject(it.readBytes().toString(Charsets.UTF_8))) }
    }.getOrDefault(emptyMap())

    private suspend fun loadLanguage(language: String) {
        val strings = try {
            Json.strings(api.get("/api/i18n/$language"))   // includes every game's strings
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            bundled(language)
        }
        _catalog.value = Catalog(language, strings)
        prefs.edit().putString("language", language).apply()
    }

    fun setLanguage(language: String) {
        if (language == _catalog.value.language) return
        if (_state.value.stage != Stage.Main || !_state.value.online) {
            _catalog.value = Catalog(language, bundled(language))   // before pairing: this tablet only
            prefs.edit().putString("language", language).apply()
            return
        }
        launchApi {
            api.post("/api/ui", JSONObject().put("language", language))   // the projector follows
            loadLanguage(language)
        }
    }

    // ------------------------------------------------------------------ find the PC + pair

    private fun tokenKey(host: String, port: Int) = "token@$host:$port"

    fun scan() {
        if (_state.value.scanning) return
        _state.update { it.copy(stage = Stage.Connect, scanning = true, error = null) }
        viewModelScope.launch {
            val found = Discovery.scan(getApplication(), Net.DEFAULT_PORT, prefs.getString("host", null))
            _state.update { it.copy(scanning = false, scanned = true, found = found) }
        }
    }

    fun chooseTyped(text: String) {
        val address = Net.parseAddress(text)
        if (address == null) {
            _state.update { it.copy(error = t("connect.unreachable", "address" to text.trim())) }
            return
        }
        choose(address.first, address.second)
    }

    fun choose(host: String, port: Int, pin: String = "") {
        viewModelScope.launch {
            _state.update { it.copy(busy = true, error = null) }
            val pc = Discovery.probe(host, port, patient = true)
            when {
                pc == null -> _state.update { it.copy(busy = false, error = t("connect.unreachable", "address" to "$host:$port")) }
                pc.api != API_VERSION -> _state.update { it.copy(busy = false, error = t("connect.version_mismatch")) }
                else -> {
                    prefs.edit().putString("host", host).putInt("port", port).apply()
                    val token = prefs.getString(tokenKey(host, port), null)
                    if (token != null) {
                        api.setServer(host, port, token)
                        _state.update { it.copy(busy = false, host = host, port = port, pcName = pc.name, stage = Stage.Main) }
                        connect()
                    } else {
                        _state.update {
                            it.copy(busy = false, host = host, port = port, pcName = pc.name, stage = Stage.Pair, pinPrefill = pin)
                        }
                        if (pin.length == 6) pair(pin, defaultDeviceName())
                    }
                }
            }
        }
    }

    fun defaultDeviceName(): String = prefs.getString("device_name", null) ?: Build.MODEL ?: "Tablet"

    fun pair(pin: String, name: String) {
        val s = _state.value
        val host = s.host ?: return
        viewModelScope.launch {
            _state.update { it.copy(busy = true, error = null) }
            try {
                api.setServer(host, s.port, null)
                val deviceName = name.trim().ifEmpty { defaultDeviceName() }
                val resp = api.post("/api/pair", JSONObject().put("pin", pin.trim()).put("name", deviceName))
                val token = resp.getString("token")
                prefs.edit().putString(tokenKey(host, s.port), token).putString("device_name", deviceName).apply()
                api.setServer(host, s.port, token)
                _state.update { it.copy(busy = false, stage = Stage.Main, pinPrefill = "") }
                connect()
            } catch (e: CancellationException) {
                throw e
            } catch (e: ApiError) {
                val key = if (e.detail == "locked") "pair.error_locked" else "pair.error_invalid"
                _state.update { it.copy(busy = false, error = t(key)) }
            } catch (e: Exception) {
                _state.update { it.copy(busy = false, error = t("connect.unreachable", "address" to "$host:${s.port}")) }
            }
        }
    }

    /** dropshot://pair?host=..&port=..&pin=.. from the PC's install page. */
    fun handleLink(uri: Uri) {
        if (uri.scheme != "dropshot" || uri.host != "pair") return
        val host = uri.getQueryParameter("host") ?: return
        val port = uri.getQueryParameter("port")?.toIntOrNull() ?: Net.DEFAULT_PORT
        val address = Net.parseAddress("$host:$port") ?: return
        closeSocket()
        choose(address.first, address.second, uri.getQueryParameter("pin").orEmpty().filter(Char::isDigit).take(6))
    }

    /** Back to the PC search (the token for this PC is kept, so coming back needs no PIN). */
    fun changePc() {
        closeSocket()
        connectJob?.cancel()
        retryJob?.cancel()
        prefs.edit().remove("host").remove("port").apply()
        _state.update { State(languages = it.languages) }
        scan()
    }

    private fun unpaired() {
        val s = _state.value
        closeSocket()
        s.host?.let { prefs.edit().remove(tokenKey(it, s.port)).apply() }
        _state.update { it.copy(stage = Stage.Pair, online = false, error = null) }
    }

    // ------------------------------------------------------------------ live link

    /** Activity visible: (re)connect. */
    fun resume() {
        paused = false
        if (_state.value.stage == Stage.Main && socket == null && connectJob?.isActive != true) connect()
    }

    /**
     * Activity hidden (another app, screen off): drop the link. If the machine is feeding, the PC
     * stops it, because a controller nobody is looking at cannot press STOP.
     */
    fun pause() {
        paused = true
        connectJob?.cancel()
        retryJob?.cancel()
        closeSocket()
        _state.update { it.copy(online = false) }
    }

    private fun connect() {
        if (paused) return
        connectJob?.cancel()
        connectJob = viewModelScope.launch {
            try {
                applyBootstrap(api.get("/api/bootstrap"))
                if (!paused) openSocket()
            } catch (e: CancellationException) {
                throw e
            } catch (e: ApiError) {
                if (e.status == 401) unpaired() else offlineRetry()
            } catch (e: Exception) {
                offlineRetry()
            }
        }
    }

    private fun offlineRetry() {
        _state.update { it.copy(online = false) }
        if (paused) return
        val wait = minOf(5000L, 500L shl minOf(retry, 4))
        retry++
        retryJob?.cancel()
        retryJob = viewModelScope.launch {
            delay(wait)
            connect()
        }
    }

    private suspend fun applyBootstrap(o: JSONObject) {
        val ui = Json.ui(o.optJSONObject("ui"))
        _state.update {
            it.copy(
                loaded = true,
                games = Json.games(o.optJSONArray("games")),
                activeGame = o.str("active_game"),
                machine = Json.machine(o.optJSONObject("machine")) ?: it.machine,
                languages = ui?.languages?.takeIf { l -> l.isNotEmpty() } ?: it.languages,
                syntheticVision = o.optJSONObject("vision")?.optBoolean("synthetic", true) ?: true,
            )
        }
        if (ui != null) loadLanguage(ui.language)
    }

    private fun openSocket() {
        closeSocket()
        val generation = ++socketGeneration
        socket = http.newWebSocket(api.socketRequest(), object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                viewModelScope.launch { if (generation == socketGeneration) onSocketOpen(webSocket) }
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                viewModelScope.launch { if (generation == socketGeneration) onSocketMessage(text) }
            }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                webSocket.close(1000, null)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                viewModelScope.launch { if (generation == socketGeneration) onSocketGone(unauthorized = code == 4401) }
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                val code = response?.code
                viewModelScope.launch { if (generation == socketGeneration) onSocketGone(unauthorized = code == 401 || code == 403) }
            }
        })
    }

    private fun closeSocket() {
        socketGeneration++
        heartbeatJob?.cancel()
        socket?.close(1000, null)
        socket = null
    }

    private fun onSocketOpen(ws: WebSocket) {
        retry = 0
        _state.update { it.copy(online = true) }
        heartbeatJob?.cancel()
        heartbeatJob = viewModelScope.launch {
            while (isActive) {
                ws.send("""{"op":"hb"}""")   // the PC STOPs the machine if these stop while it feeds
                delay(1000)
            }
        }
    }

    private suspend fun onSocketMessage(text: String) {
        val message = runCatching { JSONObject(text) }.getOrNull() ?: return
        val data = message.optJSONObject("data") ?: JSONObject()
        when (message.optString("subject")) {
            "controller.hello" -> applyBootstrap(data)
            "machine.status" -> Json.machine(data)?.let { m -> _state.update { it.copy(machine = m) } }
            "platform.ui.state" -> {
                val ui = Json.ui(data) ?: return
                if (ui.languages.isNotEmpty()) _state.update { it.copy(languages = ui.languages) }
                if (ui.language != _catalog.value.language) loadLanguage(ui.language)
            }
            "platform.games.active" -> {
                val id = data.str("game_id")
                _state.update { it.copy(activeGame = id, startingGame = if (it.startingGame == id) null else it.startingGame) }
            }
        }
    }

    private fun onSocketGone(unauthorized: Boolean) {
        heartbeatJob?.cancel()
        socket = null
        if (unauthorized) unpaired() else offlineRetry()
    }

    // ------------------------------------------------------------------ player commands

    private fun launchApi(block: suspend () -> Unit) = viewModelScope.launch {
        try {
            block()
        } catch (e: CancellationException) {
            throw e
        } catch (e: ApiError) {
            if (e.status == 401) unpaired() else say(e.detail)
        } catch (e: Exception) {
            say(t("common.offline"))
        }
    }

    fun startGame(id: String) {
        if (_state.value.startingGame != null) return
        _state.update { it.copy(startingGame = id) }
        startingJob?.cancel()
        startingJob = viewModelScope.launch {
            delay(25_000)   // the PC announces the game when its service is up; don't spin forever
            _state.update { if (it.startingGame == id) it.copy(startingGame = null) else it }
        }
        launchApi {
            try {
                val resp = api.post("/api/games/$id/start")
                if (resp.optBoolean("already_active")) _state.update { it.copy(activeGame = id, startingGame = null) }
            } catch (e: Exception) {
                _state.update { it.copy(startingGame = null) }
                throw e
            }
        }
    }

    fun goHome() = launchApi { api.post("/api/games/stop") }

    fun gameAction(gameId: String, actionId: String) = launchApi { api.post("/api/games/$gameId/actions/$actionId") }

    /** connect | arm | disarm | clear-fault */
    fun machine(action: String) = launchApi {
        Json.machine(api.post("/api/machine/$action"))?.let { m -> _state.update { it.copy(machine = m) } }
    }

    fun command(action: String, vararg fields: Pair<String, Int>) = launchApi {
        val body = JSONObject().put("action", action)
        for ((name, value) in fields) body.put(name, value)
        api.post("/api/machine/command", body)
    }

    fun stop() = command("stop")

    fun armAndStart() = launchApi {
        Json.machine(api.post("/api/machine/arm"))?.let { m -> _state.update { it.copy(machine = m) } }
        api.post("/api/machine/command", JSONObject().put("action", "start"))
    }

    /** DIR pad: many quick presses become one Bluetooth write. */
    fun aim(lrIndex: Int, udIndex: Int) {
        aimJob?.cancel()
        aimJob = viewModelScope.launch {
            delay(120)
            command("aim", "aim_lr" to MachineSpec.lrRaw(lrIndex), "aim_ud" to MachineSpec.udRaw(udIndex))
        }
    }

    suspend fun image(path: String): ImageBitmap? = images[path] ?: api.image(path)?.also { images[path] = it }

    override fun onCleared() {
        closeSocket()
        super.onCleared()
    }
}
