package com.mobiledatabackup.pro

import android.Manifest
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat

class MainActivity : AppCompatActivity() {

    private lateinit var consentManager: ConsentManager
    private lateinit var statusText: TextView

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { results ->
        val granted = results.count { it.value }
        statusText.text = "Permissions updated: $granted/${results.size} granted.\n" +
            "Bridge running: ${BackupBridgeService.isRunning}"
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        consentManager = ConsentManager(this)

        val root = ScrollView(this)
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 64, 48, 64)
        }

        val title = TextView(this).apply {
            text = "Mobile Data Backup Pro\nAndroid Companion"
            textSize = 22f
            setPadding(0, 0, 0, 24)
        }

        statusText = TextView(this).apply {
            text = "USB Bridge: ${if (BackupBridgeService.isRunning) "ACTIVE (port 29876)" else "STOPPED"}\n" +
                "Consent Authorized: ${consentManager.isBackupAuthorized}"
            textSize = 15f
            setPadding(0, 0, 0, 24)
        }

        val consentSwitch = Switch(this).apply {
            text = "Authorize USB Backup & Restore"
            isChecked = consentManager.isBackupAuthorized
            setOnCheckedChangeListener { _, isChecked ->
                consentManager.isBackupAuthorized = isChecked
                if (isChecked) {
                    consentManager.setAuthorizedCategories(
                        setOf("contacts", "call_logs", "sms_messages", "calendar", "installed_apps")
                    )
                }
                refreshStatus()
            }
        }

        val btnPermissions = Button(this).apply {
            text = "Grant Backup Permissions"
            setOnClickListener { requestAllPermissions() }
        }

        val btnStartBridge = Button(this).apply {
            text = "Start USB Backup Bridge"
            setOnClickListener {
                val svc = Intent(this@MainActivity, BackupBridgeService::class.java)
                ContextCompat.startForegroundService(this@MainActivity, svc)
                statusText.postDelayed({ refreshStatus() }, 400)
            }
        }

        val btnStopBridge = Button(this).apply {
            text = "Stop USB Backup Bridge"
            setOnClickListener {
                stopService(Intent(this@MainActivity, BackupBridgeService::class.java))
                statusText.postDelayed({ refreshStatus() }, 400)
            }
        }

        layout.addView(title)
        layout.addView(statusText)
        layout.addView(consentSwitch)
        layout.addView(btnPermissions)
        layout.addView(btnStartBridge)
        layout.addView(btnStopBridge)
        root.addView(layout)
        setContentView(root)
    }

    private fun refreshStatus() {
        statusText.text = "USB Bridge: ${if (BackupBridgeService.isRunning) "ACTIVE (port 29876)" else "STOPPED"}\n" +
            "Consent Authorized: ${consentManager.isBackupAuthorized}"
    }

    private fun requestAllPermissions() {
        val perms = mutableListOf(
            Manifest.permission.READ_CONTACTS,
            Manifest.permission.WRITE_CONTACTS,
            Manifest.permission.READ_CALL_LOG,
            Manifest.permission.READ_SMS,
            Manifest.permission.READ_CALENDAR,
            Manifest.permission.WRITE_CALENDAR
        )
        if (Build.VERSION.SDK_INT >= 33) {
            perms.add(Manifest.permission.READ_MEDIA_IMAGES)
            perms.add(Manifest.permission.READ_MEDIA_VIDEO)
            perms.add(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            perms.add(Manifest.permission.READ_EXTERNAL_STORAGE)
        }
        permissionLauncher.launch(perms.toTypedArray())
    }
}
