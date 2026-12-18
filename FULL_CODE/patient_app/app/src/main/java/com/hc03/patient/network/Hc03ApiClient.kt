package com.hc03.patient.network

import com.hc03.patient.data.EnrollmentSession
import com.hc03.patient.data.RegisteredLocalDevice
import com.hc03.patient.wearable.AdapterType
import com.hc03.patient.wearable.Provenance
import com.hc03.patient.wearable.TelemetryMeasurement
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL

class Hc03ApiClient {

    private suspend fun request(
        baseUrl: String,
        method: String,
        path: String,
        token: String? = null,
        body: JSONObject? = null
    ): JSONObject = withContext(Dispatchers.IO) {
        val url = URL("${baseUrl.trimEnd('/')}$path")
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 10_000
            readTimeout = 20_000
            setRequestProperty("Accept", "application/json")
            if (token != null) {
                setRequestProperty("Authorization", "Bearer $token")
            }
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json")
            }
        }
        try {
            if (body != null) {
                OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { it.write(body.toString()) }
            }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else (conn.errorStream ?: conn.inputStream)
            val text = BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { it.readText() }
            val json = if (text.isBlank()) JSONObject() else JSONObject(text)
            if (code !in 200..299) {
                val detail = json.optString("detail", json.optString("error", "HTTP $code"))
                throw IllegalStateException("Server error ($code): $detail")
            }
            json
        } finally {
            conn.disconnect()
        }
    }

    suspend fun enrollWithCode(
        baseUrl: String,
        code: String,
        consentAccepted: Boolean,
        sharingPrefs: Map<String, Boolean>
    ): EnrollmentSession {
        val payload = JSONObject()
            .put("enrollment_code", code.trim())
            .put("consent_accepted", consentAccepted)
            .put("sharing_preferences", JSONObject(sharingPrefs))
        val res = request(baseUrl, "POST", "/api/v1/patient/enroll", body = payload)
        return EnrollmentSession(
            serverUrl = baseUrl.trimEnd('/'),
            patientToken = res.getString("patient_token"),
            enrollmentId = res.getString("enrollment_id"),
            entityPatientId = res.getString("entity_patient_id"),
            status = res.getString("status"),
            consentGranted = true,
            shareHr = sharingPrefs["heart_rate"] ?: true,
            shareSpo2 = sharingPrefs["spo2"] ?: true,
            shareSteps = sharingPrefs["steps"] ?: true,
            shareSleep = sharingPrefs["sleep"] ?: true,
            shareCheckins = sharingPrefs["checkins"] ?: true
        )
    }

    suspend fun updateConsent(
        session: EnrollmentSession,
        consentGranted: Boolean,
        sharingPrefs: Map<String, Boolean>,
        monitoringStatus: String? = null
    ): JSONObject {
        val body = JSONObject()
            .put("consent_granted", consentGranted)
            .put("sharing_preferences", JSONObject(sharingPrefs))
        if (monitoringStatus != null) body.put("monitoring_status", monitoringStatus)
        return request(session.serverUrl, "PATCH", "/api/v1/patient/consent", session.patientToken, body)
    }

    suspend fun registerDevice(
        session: EnrollmentSession,
        adapterType: AdapterType,
        deviceName: String,
        deviceIdentifier: String,
        firmwareVersion: String?,
        capabilities: List<String>,
        provenance: Provenance,
        batteryPct: Int?
    ): RegisteredLocalDevice {
        val body = JSONObject()
            .put("adapter_type", adapterType.wireValue)
            .put("device_name", deviceName)
            .put("device_identifier", deviceIdentifier)
            .put("firmware_version", firmwareVersion ?: JSONObject.NULL)
            .put("capabilities", JSONArray(capabilities))
            .put("provenance", provenance.wireValue)
            .put("battery_pct", batteryPct ?: JSONObject.NULL)
            .put("connection_state", "connected")
        val res = request(session.serverUrl, "POST", "/api/v1/patient/devices", session.patientToken, body)
        return RegisteredLocalDevice(
            backendDeviceId = res.getString("device_id"),
            adapterType = adapterType,
            deviceName = res.getString("device_name"),
            deviceIdentifier = res.getString("device_identifier"),
            firmwareVersion = firmwareVersion,
            provenance = provenance,
            batteryPct = if (res.isNull("last_battery_pct")) batteryPct else res.getInt("last_battery_pct"),
            capabilities = capabilities
        )
    }

    suspend fun revokeDevice(session: EnrollmentSession, deviceId: String): JSONObject =
        request(session.serverUrl, "POST", "/api/v1/patient/devices/$deviceId/revoke", session.patientToken, JSONObject())

    suspend fun uploadTelemetryBatch(
        session: EnrollmentSession,
        device: RegisteredLocalDevice,
        measurements: List<TelemetryMeasurement>,
        batteryPct: Int?,
        connectionState: String
    ): JSONObject {
        val arr = JSONArray()
        measurements.forEach { m ->
            arr.put(
                JSONObject()
                    .put("source_adapter", m.sourceAdapter.wireValue)
                    .put("measurement_type", m.measurementType)
                    .put("value_num", m.valueNum ?: JSONObject.NULL)
                    .put("value_text", m.valueText ?: JSONObject.NULL)
                    .put("unit", m.unit)
                    .put("measured_at", m.measuredAtIso)
                    .put("quality_status", m.qualityStatus)
                    .put("source_record_id", m.sourceRecordId)
                    .put("provenance", m.provenance.wireValue)
                    .put("metadata", JSONObject(m.metadata))
            )
        }
        val body = JSONObject()
            .put("device_id", device.backendDeviceId)
            .put("source_adapter", device.adapterType.wireValue)
            .put("provenance", device.provenance.wireValue)
            .put("battery_pct", batteryPct ?: JSONObject.NULL)
            .put("connection_state", connectionState)
            .put("measurements", arr)
        return request(session.serverUrl, "POST", "/api/v1/patient/telemetry/batch", session.patientToken, body)
    }

    suspend fun submitCheckin(
        session: EnrollmentSession,
        feelingScore: Int,
        symptoms: List<String>,
        medicationTaken: Boolean,
        callbackRequested: Boolean,
        callbackReason: String?,
        notes: String
    ): JSONObject {
        val body = JSONObject()
            .put("feeling_score", feelingScore)
            .put("symptoms", JSONArray(symptoms))
            .put("medication_taken", medicationTaken)
            .put("callback_requested", callbackRequested)
            .put("callback_reason", callbackReason ?: JSONObject.NULL)
            .put("notes", notes)
        return request(session.serverUrl, "POST", "/api/v1/patient/checkins", session.patientToken, body)
    }

    suspend fun fetchPatientDashboard(session: EnrollmentSession): JSONObject =
        request(session.serverUrl, "GET", "/api/v1/patient/dashboard", session.patientToken)
}
