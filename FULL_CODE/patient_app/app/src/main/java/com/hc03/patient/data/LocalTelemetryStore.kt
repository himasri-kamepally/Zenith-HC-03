package com.hc03.patient.data

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import com.hc03.patient.BuildConfig
import com.hc03.patient.wearable.AdapterType
import com.hc03.patient.wearable.Provenance
import com.hc03.patient.wearable.TelemetryMeasurement
import org.json.JSONObject

data class EnrollmentSession(
    val serverUrl: String,
    val patientToken: String,
    val enrollmentId: String,
    val entityPatientId: String,
    val status: String,
    val consentGranted: Boolean,
    val shareHr: Boolean = true,
    val shareSpo2: Boolean = true,
    val shareSteps: Boolean = true,
    val shareSleep: Boolean = true,
    val shareCheckins: Boolean = true
)

data class RegisteredLocalDevice(
    val backendDeviceId: String,
    val adapterType: AdapterType,
    val deviceName: String,
    val deviceIdentifier: String,
    val firmwareVersion: String?,
    val provenance: Provenance,
    val batteryPct: Int?,
    val capabilities: List<String>
)

data class BufferedRecord(
    val id: Long,
    val deviceId: String,
    val measurement: TelemetryMeasurement,
    val retryCount: Int
)

class LocalTelemetryStore(context: Context) : SQLiteOpenHelper(context, "hc03_patient_local.db", null, 1) {

    private val prefs = context.getSharedPreferences("hc03_patient_prefs", Context.MODE_PRIVATE)

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS telemetry_buffer (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                backend_device_id TEXT NOT NULL,
                source_adapter TEXT NOT NULL,
                measurement_type TEXT NOT NULL,
                value_num REAL,
                value_text TEXT,
                unit TEXT NOT NULL,
                measured_at TEXT NOT NULL,
                quality_status TEXT NOT NULL,
                source_record_id TEXT NOT NULL,
                provenance TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                sync_state TEXT NOT NULL DEFAULT 'pending',
                retry_count INTEGER NOT NULL DEFAULT 0,
                UNIQUE(source_adapter, measurement_type, measured_at, source_record_id, provenance)
            )
            """.trimIndent()
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit

    fun getServerUrl(): String =
        prefs.getString("server_url", BuildConfig.DEFAULT_SERVER_URL) ?: BuildConfig.DEFAULT_SERVER_URL

    fun setServerUrl(url: String) {
        prefs.edit().putString("server_url", url.trim().trimEnd('/')).apply()
    }

    fun getSession(): EnrollmentSession? {
        val token = prefs.getString("patient_token", null) ?: return null
        val enrId = prefs.getString("enrollment_id", null) ?: return null
        val entId = prefs.getString("entity_patient_id", "") ?: ""
        return EnrollmentSession(
            serverUrl = getServerUrl(),
            patientToken = token,
            enrollmentId = enrId,
            entityPatientId = entId,
            status = prefs.getString("enrollment_status", "active") ?: "active",
            consentGranted = prefs.getBoolean("consent_granted", true),
            shareHr = prefs.getBoolean("share_hr", true),
            shareSpo2 = prefs.getBoolean("share_spo2", true),
            shareSteps = prefs.getBoolean("share_steps", true),
            shareSleep = prefs.getBoolean("share_sleep", true),
            shareCheckins = prefs.getBoolean("share_checkins", true)
        )
    }

    fun saveSession(session: EnrollmentSession) {
        prefs.edit()
            .putString("server_url", session.serverUrl.trim().trimEnd('/'))
            .putString("patient_token", session.patientToken)
            .putString("enrollment_id", session.enrollmentId)
            .putString("entity_patient_id", session.entityPatientId)
            .putString("enrollment_status", session.status)
            .putBoolean("consent_granted", session.consentGranted)
            .putBoolean("share_hr", session.shareHr)
            .putBoolean("share_spo2", session.shareSpo2)
            .putBoolean("share_steps", session.shareSteps)
            .putBoolean("share_sleep", session.shareSleep)
            .putBoolean("share_checkins", session.shareCheckins)
            .apply()
    }

    fun clearSession() {
        prefs.edit()
            .remove("patient_token")
            .remove("enrollment_id")
            .remove("entity_patient_id")
            .remove("active_device_json")
            .remove("patient_dashboard")
            .remove("last_sync_summary")
            .apply()
        writableDatabase.delete("telemetry_buffer", null, null)
    }

    fun getCachedDashboard(): JSONObject? = prefs.getString("patient_dashboard", null)?.let {
        runCatching { JSONObject(it) }.getOrNull()
    }

    fun cacheDashboard(dashboard: JSONObject) {
        prefs.edit().putString("patient_dashboard", dashboard.toString()).apply()
    }

    fun getActiveDevice(): RegisteredLocalDevice? {
        val raw = prefs.getString("active_device_json", null) ?: return null
        return try {
            val o = JSONObject(raw)
            val capsArr = o.optJSONArray("capabilities")
            val caps = mutableListOf<String>()
            if (capsArr != null) {
                for (i in 0 until capsArr.length()) caps.add(capsArr.getString(i))
            }
            RegisteredLocalDevice(
                backendDeviceId = o.getString("backendDeviceId"),
                adapterType = AdapterType.entries.first { it.wireValue == o.getString("adapterType") },
                deviceName = o.getString("deviceName"),
                deviceIdentifier = o.getString("deviceIdentifier"),
                firmwareVersion = o.optString("firmwareVersion").ifBlank { null },
                provenance = Provenance.entries.first { it.wireValue == o.getString("provenance") },
                batteryPct = if (o.has("batteryPct") && !o.isNull("batteryPct")) o.getInt("batteryPct") else null,
                capabilities = caps
            )
        } catch (_: Exception) {
            null
        }
    }

    fun saveActiveDevice(dev: RegisteredLocalDevice?) {
        if (dev == null) {
            prefs.edit().remove("active_device_json").apply()
            return
        }
        val o = JSONObject()
            .put("backendDeviceId", dev.backendDeviceId)
            .put("adapterType", dev.adapterType.wireValue)
            .put("deviceName", dev.deviceName)
            .put("deviceIdentifier", dev.deviceIdentifier)
            .put("firmwareVersion", dev.firmwareVersion ?: "")
            .put("provenance", dev.provenance.wireValue)
            .put("batteryPct", dev.batteryPct)
            .put("capabilities", org.json.JSONArray(dev.capabilities))
        prefs.edit().putString("active_device_json", o.toString()).apply()
    }

    fun getLastSyncSummary(): String =
        prefs.getString("last_sync_summary", "Not synced yet") ?: "Not synced yet"

    fun setLastSyncSummary(summary: String) {
        prefs.edit().putString("last_sync_summary", summary).apply()
    }

    fun enqueueMeasurements(backendDeviceId: String, measurements: List<TelemetryMeasurement>): Int {
        var inserted = 0
        writableDatabase.beginTransaction()
        try {
            for (m in measurements) {
                val cv = ContentValues().apply {
                    put("backend_device_id", backendDeviceId)
                    put("source_adapter", m.sourceAdapter.wireValue)
                    put("measurement_type", m.measurementType)
                    if (m.valueNum != null) put("value_num", m.valueNum) else putNull("value_num")
                    if (m.valueText != null) put("value_text", m.valueText) else putNull("value_text")
                    put("unit", m.unit)
                    put("measured_at", m.measuredAtIso)
                    put("quality_status", m.qualityStatus)
                    put("source_record_id", m.sourceRecordId)
                    put("provenance", m.provenance.wireValue)
                    put("metadata_json", JSONObject(m.metadata).toString())
                    put("sync_state", "pending")
                    put("retry_count", 0)
                }
                val res = writableDatabase.insertWithOnConflict(
                    "telemetry_buffer",
                    null,
                    cv,
                    SQLiteDatabase.CONFLICT_IGNORE
                )
                if (res != -1L) inserted++
            }
            writableDatabase.setTransactionSuccessful()
        } finally {
            writableDatabase.endTransaction()
        }
        return inserted
    }

    fun getPendingBatch(deviceId: String, limit: Int = 250): List<BufferedRecord> {
        val out = mutableListOf<BufferedRecord>()
        val cur = readableDatabase.rawQuery(
            """
            SELECT id, backend_device_id, source_adapter, measurement_type, value_num, value_text,
                   unit, measured_at, quality_status, source_record_id, provenance, metadata_json, retry_count
            FROM telemetry_buffer
            WHERE sync_state = 'pending' AND backend_device_id = ? AND retry_count < 6
            ORDER BY id ASC LIMIT ?
            """.trimIndent(),
            arrayOf(deviceId, limit.toString())
        )
        cur.use {
            while (it.moveToNext()) {
                val adapterStr = it.getString(2)
                val provStr = it.getString(10)
                val metaObj = JSONObject(it.getString(11))
                val metaMap = mutableMapOf<String, String>()
                metaObj.keys().forEach { k -> metaMap[k] = metaObj.optString(k) }
                out.add(
                    BufferedRecord(
                        id = it.getLong(0),
                        deviceId = it.getString(1),
                        measurement = TelemetryMeasurement(
                            sourceAdapter = AdapterType.entries.first { a -> a.wireValue == adapterStr },
                            measurementType = it.getString(3),
                            valueNum = if (it.isNull(4)) null else it.getDouble(4),
                            valueText = if (it.isNull(5)) null else it.getString(5),
                            unit = it.getString(6),
                            measuredAtIso = it.getString(7),
                            qualityStatus = it.getString(8),
                            sourceRecordId = it.getString(9),
                            provenance = Provenance.entries.first { p -> p.wireValue == provStr },
                            metadata = metaMap
                        ),
                        retryCount = it.getInt(12)
                    )
                )
            }
        }
        return out
    }

    fun pendingCount(): Int {
        val cur = readableDatabase.rawQuery("SELECT COUNT(*) FROM telemetry_buffer WHERE sync_state = 'pending'", null)
        cur.use { return if (it.moveToFirst()) it.getInt(0) else 0 }
    }

    fun markSynced(ids: List<Long>) {
        if (ids.isEmpty()) return
        val placeholders = ids.joinToString(",") { "?" }
        writableDatabase.execSQL(
            "UPDATE telemetry_buffer SET sync_state = 'synced' WHERE id IN ($placeholders)",
            ids.map { it.toString() }.toTypedArray()
        )
    }

    fun incrementRetry(ids: List<Long>) {
        if (ids.isEmpty()) return
        val placeholders = ids.joinToString(",") { "?" }
        writableDatabase.execSQL(
            "UPDATE telemetry_buffer SET retry_count = retry_count + 1 WHERE id IN ($placeholders)",
            ids.map { it.toString() }.toTypedArray()
        )
    }
}
