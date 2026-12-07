package com.dropshot.controller

import org.json.JSONArray
import org.json.JSONObject

data class FoundPc(val host: String, val port: Int, val name: String, val api: Int)

/** A button the active game declared in its game.yaml (controller.actions). */
data class GameAction(val id: String, val labelKey: String, val confirm: Boolean)

data class GameControls(val machinePanel: Boolean, val demoShot: Boolean, val actions: List<GameAction>)

data class GameInfo(val id: String, val name: String, val tile: String?, val controls: GameControls)

data class MachineFault(val code: Int, val text: String)

data class MachineStatus(
    val backend: String,
    val connected: Boolean,
    val armed: Boolean,
    val running: Boolean,
    val batteryRaw: Int?,
    val fault: MachineFault?,
    val settings: Map<String, Int?>,
)

data class UiInfo(val language: String, val languages: List<String>)

/** A string field that may be JSON null (``optString`` would return the text "null"). */
fun JSONObject.str(key: String): String? = if (isNull(key)) null else optString(key)

private fun JSONObject.int(key: String): Int? = if (isNull(key)) null else optInt(key)

/** JSON from the PC (gateway controller API) -> models. */
object Json {
    fun games(array: JSONArray?): List<GameInfo> {
        if (array == null) return emptyList()
        return (0 until array.length()).mapNotNull { i ->
            val g = array.optJSONObject(i) ?: return@mapNotNull null
            val c = g.optJSONObject("controls") ?: JSONObject()
            val actions = c.optJSONArray("actions") ?: JSONArray()
            GameInfo(
                id = g.optString("id"),
                name = g.optString("name"),
                tile = g.str("tile"),
                controls = GameControls(
                    machinePanel = c.optBoolean("machine_panel", true),
                    demoShot = c.optBoolean("demo_shot", false),
                    actions = (0 until actions.length()).mapNotNull { j ->
                        val a = actions.optJSONObject(j) ?: return@mapNotNull null
                        GameAction(a.optString("id"), a.optString("label_key"), a.optBoolean("confirm", false))
                    },
                ),
            )
        }
    }

    fun machine(o: JSONObject?): MachineStatus? {
        if (o == null || !o.has("connected")) return null
        val fault = o.optJSONObject("last_fault")
        val settings = o.optJSONObject("settings") ?: JSONObject()
        return MachineStatus(
            backend = o.optString("backend"),
            connected = o.optBoolean("connected"),
            armed = o.optBoolean("armed"),
            running = o.optBoolean("running"),
            batteryRaw = o.int("battery_raw"),
            fault = fault?.let { MachineFault(it.optInt("code"), it.optString("text")) },
            settings = settings.keys().asSequence().associateWith { settings.int(it) },
        )
    }

    fun ui(o: JSONObject?): UiInfo? {
        if (o == null || !o.has("language")) return null
        val list = o.optJSONArray("languages") ?: JSONArray()
        return UiInfo(o.optString("language"), (0 until list.length()).map { list.optString(it) })
    }

    fun strings(o: JSONObject): Map<String, String> = o.keys().asSequence().associateWith { o.optString(it) }
}
