package com.dropshot.controller

import kotlin.math.roundToInt

/** Version of the PC's controller API this app speaks (gateway core.CONTROLLER_API_VERSION). */
const val API_VERSION = 1

/**
 * PUSUN ranges, as in docs/pusun-ble-protocol.md and the machine service's checks.
 * Aim direction on the real machine (which way is left/up) is NOT bench-verified yet.
 */
object MachineSpec {
    val MODES = listOf("fixed", "cross", "horizontal", "vertical", "volley", "smash", "random", "program", "moon", "primary")
    const val ENABLED_MODE = "fixed"   // the others need the 0x6D drill upload, not bench-tested yet

    val FREQUENCY = 1..10
    val SPEED = 1..13
    val SPIN = -6..6

    const val LR_MIN = 210
    const val LR_STEP = 60
    const val LR_MAX = 2370
    const val LR_HOME = 18             // index 18 = 1290, centre
    const val UD_MIN = 500
    const val UD_STEP = 100
    const val UD_MAX = 4500
    const val UD_HOME = 11             // index 11 = 1600

    val LR_STEPS = (LR_MAX - LR_MIN) / LR_STEP   // 36
    val UD_STEPS = (UD_MAX - UD_MIN) / UD_STEP   // 40

    fun lrRaw(index: Int) = LR_MIN + index.coerceIn(0, LR_STEPS) * LR_STEP
    fun udRaw(index: Int) = UD_MIN + index.coerceIn(0, UD_STEPS) * UD_STEP
    fun lrIndex(raw: Int) = ((raw - LR_MIN) / LR_STEP.toFloat()).roundToInt().coerceIn(0, LR_STEPS)
    fun udIndex(raw: Int) = ((raw - UD_MIN) / UD_STEP.toFloat()).roundToInt().coerceIn(0, UD_STEPS)

    /** Vendor app labels: level 1..13 -> 20..140 km/h. */
    fun speedKph(level: Int) = 10 + 10 * level

    /** Battery as 0..4 bars: the machine reports either bars (0..4) or a percentage. */
    fun batteryBars(raw: Int) = if (raw <= 4) raw.coerceAtLeast(0) else (raw.coerceAtMost(100) / 25f).roundToInt()
}

object Net {
    const val DEFAULT_PORT = 8780
    private val HOST = Regex("^[A-Za-z0-9.-]+$")

    /** "192.168.1.20", "192.168.1.20:8780" or "http://192.168.1.20:8780/" -> host and port. */
    fun parseAddress(text: String): Pair<String, Int>? {
        var s = text.trim()
        s = s.replaceFirst(Regex("^[A-Za-z]+://"), "")
        s = s.substringBefore('/').substringBefore('#').substringBefore('?')
        if (s.isEmpty()) return null
        val colon = s.lastIndexOf(':')
        val host = if (colon > 0) s.substring(0, colon) else s
        val port = if (colon > 0) s.substring(colon + 1).toIntOrNull() ?: return null else DEFAULT_PORT
        if (port !in 1..65535 || !HOST.matches(host)) return null
        return host to port
    }

    /**
     * Addresses to probe for the PC: the tablet's own subnet, at most a /24 (a /16 would be 65k
     * probes), without the tablet itself.
     */
    fun scanCandidates(ip: String, prefixLength: Int): List<String> {
        val parts = ip.split('.').map { it.toIntOrNull() ?: return emptyList() }
        if (parts.size != 4 || parts.any { it !in 0..255 }) return emptyList()
        val prefix = prefixLength.coerceIn(24, 30)
        val own = parts.fold(0L) { acc, b -> acc * 256 + b }
        val mask = (0xFFFFFFFFL shl (32 - prefix)) and 0xFFFFFFFFL
        val network = own and mask
        val size = 1L shl (32 - prefix)
        return (1 until size - 1).map { network + it }.filter { it != own }.map(::dotted)
    }

    private fun dotted(value: Long) = (3 downTo 0).joinToString(".") { ((value shr (8 * it)) and 0xFF).toString() }
}

/** Player text: the PC's i18n catalog (platform + game strings) for one language. */
class Catalog(val language: String, private val strings: Map<String, String>) {
    fun t(key: String, vararg values: Pair<String, Any?>): String {
        var text = strings[key] ?: key
        for ((name, value) in values) text = text.replace("{$name}", value.toString())
        return text
    }

    fun has(key: String) = strings.containsKey(key)

    companion object {
        /** Language to start in before the PC says which one is active. */
        fun deviceLanguage(deviceCode: String) = when (deviceCode.lowercase()) {
            "th" -> "th"
            "zh" -> "zh"
            else -> "en"
        }
    }
}
