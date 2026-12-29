package com.mobiledatabackup.pro

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.mobiledatabackup.pro.data.BackupSessionEntity
import com.mobiledatabackup.pro.data.CompanionDatabase
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.PrintWriter
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.security.MessageDigest
import java.util.concurrent.Executors

class BackupBridgeService : Service() {

    companion object {
        const val PORT = 29876
        const val CHANNEL_ID = "mdbp_bridge_channel"
        @Volatile
        var isRunning: Boolean = false
    }

    private var serverSocket: ServerSocket? = null
    private val executor = Executors.newCachedThreadPool()
    private lateinit var consentManager: ConsentManager
    private lateinit var extractor: DataExtractor
    private lateinit var restorer: DataRestorer

    override fun onCreate() {
        super.onCreate()
        consentManager = ConsentManager(this)
        extractor = DataExtractor(this)
        restorer = DataRestorer(this)
        createNotificationChannel()
        startForeground(1001, buildNotification("USB Backup Bridge active on port $PORT"))
        startServer()
    }

    override fun onDestroy() {
        isRunning = false
        try {
            serverSocket?.close()
        } catch (_: Exception) {
        }
        executor.shutdownNow()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Mobile Data Backup Bridge",
                NotificationManager.IMPORTANCE_LOW
            )
            getSystemService(NotificationManager::class.java)?.createNotificationChannel(channel)
        }
    }

    private fun buildNotification(text: String): Notification {
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("Mobile Data Backup Pro")
            .setContentText(text)
            .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth)
            .setOngoing(true)
            .build()
    }

    private fun startServer() {
        isRunning = true
        executor.execute {
            try {
                serverSocket = ServerSocket(PORT, 16, InetAddress.getByName("127.0.0.1"))
                while (isRunning) {
                    val client = serverSocket?.accept() ?: break
                    executor.execute { handleClient(client) }
                }
            } catch (_: Exception) {
                isRunning = false
            }
        }
    }

    private fun handleClient(socket: Socket) {
        socket.use { s ->
            val reader = BufferedReader(InputStreamReader(s.getInputStream(), Charsets.UTF_8))
            val writer = PrintWriter(s.getOutputStream(), true, Charsets.UTF_8)
            val line = reader.readLine() ?: return
            val response = try {
                val req = JSONObject(line)
                val action = req.getString("action")
                val payload = req.optJSONObject("payload") ?: JSONObject()
                dispatch(action, payload)
            } catch (e: Exception) {
                JSONObject().apply {
                    put("ok", false)
                    put("error", e.message ?: "Unknown companion error")
                }
            }
            writer.println(response.toString())
        }
    }

    private fun sha256(text: String): String {
        val bytes = MessageDigest.getInstance("SHA-256").digest(text.toByteArray(Charsets.UTF_8))
        return bytes.joinToString("") { "%02x".format(it) }
    }

    private fun dispatch(action: String, payload: JSONObject): JSONObject {
        return when (action) {
            "PING" -> JSONObject().apply {
                put("ok", true)
                put("version", "1.0.0")
                put("authorized", consentManager.isBackupAuthorized)
            }

            "GET_CONSENT_STATUS" -> JSONObject().apply {
                put("ok", true)
                put("authorized", consentManager.isBackupAuthorized)
                put("operator", consentManager.operatorName)
                put("categories", JSONArray(consentManager.getAuthorizedCategories().toList()))
            }

            "REQUEST_CONSENT" -> {
                val op = payload.optString("operator_name", "Desktop Operator")
                consentManager.operatorName = op
                JSONObject().apply {
                    put("ok", true)
                    put("authorized", consentManager.isBackupAuthorized)
                }
            }

            "EXTRACT_DEVICE_INFO" -> {
                val data = extractor.extractDeviceInfo()
                JSONObject().apply {
                    put("ok", true)
                    put("data", data)
                    put("sha256", sha256(data.toString()))
                }
            }

            "EXTRACT_CONTACTS" -> {
                requireConsent("contacts")
                val data = extractor.extractContacts()
                JSONObject().apply {
                    put("ok", true)
                    put("count", data.length())
                    put("data", data)
                    put("sha256", sha256(data.toString()))
                }
            }

            "EXTRACT_CALL_LOGS" -> {
                requireConsent("call_logs")
                val data = extractor.extractCallLogs()
                JSONObject().apply {
                    put("ok", true)
                    put("count", data.length())
                    put("data", data)
                    put("sha256", sha256(data.toString()))
                }
            }

            "EXTRACT_SMS" -> {
                requireConsent("sms_messages")
                val data = extractor.extractSms()
                val digest = sha256(data.toString())
                logSession("EXTRACT_SMS", data.length(), "ok", digest)
                JSONObject().apply {
                    put("ok", true)
                    put("count", data.length())
                    put("default_sms_handler", extractor.isDefaultSmsApp())
                    put("data", data)
                    put("sha256", digest)
                }
            }

            "EXTRACT_CALENDAR" -> {
                requireConsent("calendar")
                val data = extractor.extractCalendarEvents()
                JSONObject().apply {
                    put("ok", true)
                    put("count", data.length())
                    put("data", data)
                    put("sha256", sha256(data.toString()))
                }
            }

            "EXTRACT_INSTALLED_APPS" -> {
                requireConsent("installed_apps")
                val data = extractor.extractInstalledApps()
                val digest = sha256(data.toString())
                logSession("EXTRACT_INSTALLED_APPS", data.length(), "ok", digest)
                JSONObject().apply {
                    put("ok", true)
                    put("count", data.length())
                    put("data", data)
                    put("sha256", digest)
                }
            }

            "EXTRACT_SAF_FILES" -> {
                val grants = CompanionDatabase.getInstance(this).dao().getAllSafGrants()
                val data = extractor.extractSafDocuments(grants.map { it.treeUri })
                val digest = sha256(data.toString())
                logSession("EXTRACT_SAF_FILES", data.length(), "ok", digest)
                JSONObject().apply {
                    put("ok", true)
                    put("count", data.length())
                    put("data", data)
                    put("sha256", digest)
                }
            }

            "RESTORE_CONTACTS" -> {
                requireConsent("contacts")
                val items = payload.optJSONArray("items") ?: JSONArray()
                val count = restorer.restoreContacts(items)
                logSession("RESTORE_CONTACTS", count, "ok", "")
                JSONObject().apply {
                    put("ok", true)
                    put("restored", count)
                }
            }

            "RESTORE_CALENDAR" -> {
                requireConsent("calendar")
                val items = payload.optJSONArray("items") ?: JSONArray()
                val count = restorer.restoreCalendarEvents(items)
                logSession("RESTORE_CALENDAR", count, "ok", "")
                JSONObject().apply {
                    put("ok", true)
                    put("restored", count)
                }
            }

            else -> JSONObject().apply {
                put("ok", false)
                put("error", "Unsupported action: $action")
            }
        }
    }

    private fun logSession(action: String, count: Int, status: String, sha256: String) {
        try {
            CompanionDatabase.getInstance(this).dao().insertBackupSession(
                BackupSessionEntity(
                    action = action,
                    itemCount = count,
                    status = status,
                    sha256 = sha256
                )
            )
        } catch (_: Exception) {
        }
    }

    private fun requireConsent(category: String) {
        if (!consentManager.isCategoryAllowed(category)) {
            throw SecurityException(
                "User consent not granted on Android Companion App for category: $category"
            )
        }
    }
}
