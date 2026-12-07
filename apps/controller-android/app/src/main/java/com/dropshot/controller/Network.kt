package com.dropshot.controller

import android.content.Context
import android.graphics.BitmapFactory
import android.net.ConnectivityManager
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.net.Inet4Address
import java.util.concurrent.TimeUnit

class ApiError(val status: Int, val detail: String) : Exception(detail)

/** REST calls to the Drop Shot PC (gateway controller API on port 8780). */
class Api(private val http: OkHttpClient) {
    @Volatile var base: String = ""
        private set
    @Volatile var token: String? = null
        private set

    fun setServer(host: String, port: Int, token: String?) {
        base = "http://$host:$port"
        this.token = token
    }

    /** WebSocket request; the token goes in the Authorization header, never in the URL. */
    fun socketRequest(): Request = Request.Builder().url("$base/ws").apply {
        token?.let { header("Authorization", "Bearer $it") }
    }.build()

    suspend fun get(path: String): JSONObject = call(Request.Builder().url(base + path).get())

    suspend fun post(path: String, body: JSONObject = JSONObject()): JSONObject =
        call(Request.Builder().url(base + path).post(body.toString().toRequestBody(JSON)))

    private suspend fun call(builder: Request.Builder): JSONObject = withContext(Dispatchers.IO) {
        token?.let { builder.header("Authorization", "Bearer $it") }
        http.newCall(builder.build()).execute().use { resp ->
            val text = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) throw ApiError(resp.code, detailOf(text) ?: "HTTP ${resp.code}")
            if (text.trimStart().startsWith("{")) JSONObject(text) else JSONObject()
        }
    }

    suspend fun image(path: String): ImageBitmap? = withContext(Dispatchers.IO) {
        runCatching {
            http.newCall(Request.Builder().url(base + path).build()).execute().use { resp ->
                val bytes = resp.body?.bytes() ?: return@use null
                if (!resp.isSuccessful) null else BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
            }
        }.getOrNull()
    }

    private fun detailOf(text: String): String? =
        runCatching { JSONObject(text).optString("detail") }.getOrNull()?.takeIf { it.isNotBlank() }

    companion object {
        private val JSON = "application/json; charset=utf-8".toMediaType()
    }
}

/** Finds the PC on the tablet's Wi-Fi: asks every neighbour for GET /api/discover. */
object Discovery {
    private val fast = OkHttpClient.Builder()
        .connectTimeout(600, TimeUnit.MILLISECONDS)
        .readTimeout(1200, TimeUnit.MILLISECONDS)
        .callTimeout(1500, TimeUnit.MILLISECONDS)
        .retryOnConnectionFailure(false)
        .build()
    private val patient = fast.newBuilder()
        .connectTimeout(3, TimeUnit.SECONDS)
        .readTimeout(4, TimeUnit.SECONDS)
        .callTimeout(5, TimeUnit.SECONDS)
        .build()

    fun ownAddress(context: Context): Pair<String, Int>? {
        val cm = context.getSystemService(ConnectivityManager::class.java) ?: return null
        val props = cm.getLinkProperties(cm.activeNetwork ?: return null) ?: return null
        val link = props.linkAddresses.firstOrNull { it.address is Inet4Address && !it.address.isLoopbackAddress }
            ?: return null
        val host = link.address.hostAddress ?: return null
        return host to link.prefixLength
    }

    suspend fun probe(host: String, port: Int, patient: Boolean): FoundPc? = withContext(Dispatchers.IO) {
        val client = if (patient) this@Discovery.patient else fast
        try {
            client.newCall(Request.Builder().url("http://$host:$port/api/discover").build()).execute().use { resp ->
                val text = resp.body?.string()
                if (!resp.isSuccessful || text == null) return@use null
                val o = JSONObject(text)
                if (o.optString("app") != "dropshot") null
                else FoundPc(host, port, o.optString("name", host), o.optInt("api", 0))
            }
        } catch (e: Exception) {
            null
        }
    }

    suspend fun scan(context: Context, port: Int, preferred: String?): List<FoundPc> = coroutineScope {
        val own = ownAddress(context)
        val hosts = buildList {
            if (preferred != null) add(preferred)
            if (own != null) addAll(Net.scanCandidates(own.first, own.second))
        }.distinct()
        val gate = Semaphore(48)
        hosts.map { host -> async(Dispatchers.IO) { gate.withPermit { probe(host, port, patient = false) } } }
            .awaitAll()
            .filterNotNull()
            .distinctBy { it.host }
    }
}
