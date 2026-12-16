package com.hc03.patient.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.hc03.patient.data.EnrollmentSession
import com.hc03.patient.data.LocalTelemetryStore
import com.hc03.patient.data.RegisteredLocalDevice
import com.hc03.patient.network.Hc03ApiClient
import com.hc03.patient.sync.BackgroundSyncWorker
import com.hc03.patient.wearable.AdapterType
import com.hc03.patient.wearable.DiscoveredWearable
import com.hc03.patient.wearable.HealthConnectAdapter
import com.hc03.patient.wearable.HealthKitContractStub
import com.hc03.patient.wearable.MoyoungBleAdapter
import com.hc03.patient.wearable.Provenance
import com.hc03.patient.wearable.StandardBleSigAdapter
import com.hc03.patient.wearable.SyntheticTelemetryAdapter
import com.hc03.patient.wearable.WearableConnectionState
import com.hc03.patient.wearable.WearableSyncSnapshot
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.time.Instant

data class PatientUiState(
    val serverUrl: String = "http://127.0.0.1:8011",
    val session: EnrollmentSession? = null,
    val activeDevice: RegisteredLocalDevice? = null,
    val selectedAdapter: AdapterType = AdapterType.MOYOUNG_BLE,
    val discoveredDevices: List<DiscoveredWearable> = emptyList(),
    val isScanning: Boolean = false,
    val isSyncing: Boolean = false,
    val connectionState: WearableConnectionState = WearableConnectionState.DISCONNECTED,
    val statusMessage: String = "Ready",
    val lastSyncSummary: String = "Not synced yet",
    val pendingBufferCount: Int = 0,
    val lastSnapshot: WearableSyncSnapshot? = null,
    val dashboardJson: JSONObject? = null,
    val healthConnectAvailable: Boolean = false,
    val healthConnectStatusText: String = "",
    val healthConnectGrantedCount: Int = 0,
    val healthKitNote: String = "",
    val errorMessage: String? = null
)

class PatientViewModel(app: Application) : AndroidViewModel(app) {
    private val store = LocalTelemetryStore(app)
    private val api = Hc03ApiClient()

    val moyoungAdapter = MoyoungBleAdapter(app)
    val standardSigAdapter = StandardBleSigAdapter(app)
    val healthConnectAdapter = HealthConnectAdapter(app)
    val syntheticAdapter = SyntheticTelemetryAdapter()
    val healthKitStub = HealthKitContractStub()

    private val _ui = MutableStateFlow(PatientUiState())
    val ui: StateFlow<PatientUiState> = _ui.asStateFlow()

    init {
        refreshLocalState()
    }

    fun refreshLocalState() {
        viewModelScope.launch {
            val (hcOk, hcMsg) = healthConnectAdapter.checkAvailability()
            val hcGranted = healthConnectAdapter.getGrantedPermissions()
            val (_, hkMsg) = healthKitStub.checkAvailability()
            val sess = store.getSession()
            _ui.value = _ui.value.copy(
                serverUrl = store.getServerUrl(),
                session = sess,
                activeDevice = store.getActiveDevice(),
                lastSyncSummary = store.getLastSyncSummary(),
                pendingBufferCount = store.pendingCount(),
                healthConnectAvailable = hcOk,
                healthConnectStatusText = hcMsg,
                healthConnectGrantedCount = hcGranted.size,
                healthKitNote = hkMsg
            )
            if (sess != null) {
                refreshDashboard()
            }
        }
    }

    fun setServerUrl(url: String) {
        store.setServerUrl(url)
        _ui.value = _ui.value.copy(serverUrl = store.getServerUrl(), errorMessage = null)
    }

    fun selectAdapter(type: AdapterType) {
        _ui.value = _ui.value.copy(selectedAdapter = type, discoveredDevices = emptyList(), errorMessage = null)
    }

    fun enroll(codeOrQrJson: String, consentAccepted: Boolean) {
        viewModelScope.launch {
            _ui.value = _ui.value.copy(errorMessage = null, statusMessage = "Enrolling with care team...")
            try {
                val parsedCode = if (codeOrQrJson.trim().startsWith("{")) {
                    JSONObject(codeOrQrJson.trim()).getString("code")
                } else {
                    codeOrQrJson.trim()
                }
                val prefs = mapOf(
                    "heart_rate" to true,
                    "spo2" to true,
                    "steps" to true,
                    "sleep" to true,
                    "checkins" to true
                )
                val sess = api.enrollWithCode(_ui.value.serverUrl, parsedCode, consentAccepted, prefs)
                store.saveSession(sess)
                BackgroundSyncWorker.schedulePeriodicSync(getApplication())
                _ui.value = _ui.value.copy(
                    session = sess,
                    statusMessage = "Enrolled successfully! Now connect your watch or choose a sync source."
                )
                refreshDashboard()
            } catch (e: Exception) {
                _ui.value = _ui.value.copy(errorMessage = e.message ?: "Enrollment failed")
            }
        }
    }

    fun scanDevices() {
        viewModelScope.launch {
            _ui.value = _ui.value.copy(isScanning = true, errorMessage = null, statusMessage = "Scanning for compatible devices...")
            try {
                val adapter = when (_ui.value.selectedAdapter) {
                    AdapterType.MOYOUNG_BLE -> moyoungAdapter
                    AdapterType.STANDARD_BLE_SIG -> standardSigAdapter
                    AdapterType.HEALTH_CONNECT -> healthConnectAdapter
                    AdapterType.SYNTHETIC_TELEMETRY -> syntheticAdapter
                    AdapterType.APPLE_HEALTHKIT_STUB -> healthKitStub
                }
                val (ok, msg) = adapter.checkAvailability()
                if (!ok) {
                    _ui.value = _ui.value.copy(isScanning = false, errorMessage = msg, statusMessage = msg)
                    return@launch
                }
                val found = adapter.discover(8_000L)
                _ui.value = _ui.value.copy(
                    isScanning = false,
                    discoveredDevices = found,
                    statusMessage = if (found.isEmpty()) "No compatible devices found nearby. Keep watch awake and disconnected from other phones."
                    else "Found ${found.size} compatible device(s)."
                )
            } catch (e: Exception) {
                _ui.value = _ui.value.copy(isScanning = false, errorMessage = e.message)
            }
        }
    }

    fun connectAndSyncDevice(target: DiscoveredWearable, triggerSpo2: Boolean = false) {
        viewModelScope.launch {
            val sess = _ui.value.session
            if (sess == null) {
                _ui.value = _ui.value.copy(errorMessage = "Please enroll with your care-team code first.")
                return@launch
            }
            if (!sess.consentGranted || sess.status != "active") {
                _ui.value = _ui.value.copy(errorMessage = "Monitoring is paused or consent is turned off in Privacy.")
                return@launch
            }
            _ui.value = _ui.value.copy(isSyncing = true, errorMessage = null)
            try {
                val adapter = when (target.adapterType) {
                    AdapterType.MOYOUNG_BLE -> moyoungAdapter
                    AdapterType.STANDARD_BLE_SIG -> standardSigAdapter
                    AdapterType.HEALTH_CONNECT -> healthConnectAdapter
                    AdapterType.SYNTHETIC_TELEMETRY -> syntheticAdapter
                    AdapterType.APPLE_HEALTHKIT_STUB -> healthKitStub
                }
                val snapshot = adapter.syncSnapshot(target, triggerOnDemandSpo2 = triggerSpo2) { st, msg ->
                    _ui.value = _ui.value.copy(connectionState = st, statusMessage = msg)
                }

                // Register device on backend (or reuse existing registration)
                val reg = api.registerDevice(
                    session = sess,
                    adapterType = snapshot.adapterType,
                    deviceName = snapshot.deviceName,
                    deviceIdentifier = snapshot.deviceIdentifier,
                    firmwareVersion = snapshot.firmwareVersion,
                    capabilities = snapshot.capabilities.map { it.wireValue },
                    provenance = snapshot.provenance,
                    batteryPct = snapshot.batteryPct
                )
                store.saveActiveDevice(reg)
                store.enqueueMeasurements(reg.backendDeviceId, snapshot.measurements)

                // Flush buffered batch to backend
                val pending = store.getPendingBatch(reg.backendDeviceId)
                var summaryText = "Collected ${snapshot.measurements.size} readings locally (buffered for upload)."
                if (pending.isNotEmpty()) {
                    try {
                        val res = api.uploadTelemetryBatch(
                            session = sess,
                            device = reg,
                            measurements = pending.map { it.measurement },
                            batteryPct = snapshot.batteryPct,
                            connectionState = "disconnected"
                        )
                        store.markSynced(pending.map { it.id })
                        val ins = res.optInt("records_inserted", 0)
                        val dedup = res.optInt("records_deduplicated", 0)
                        summaryText = "Synced ${snapshot.deviceName}: $ins new, $dedup already recorded (${snapshot.provenance.wireValue})"
                    } catch (netErr: Exception) {
                        store.incrementRetry(pending.map { it.id })
                        summaryText = "Watch read OK (${snapshot.measurements.size} readings buffered offline — will auto-retry upload: ${netErr.message})"
                    }
                }
                store.setLastSyncSummary(summaryText)
                _ui.value = _ui.value.copy(
                    isSyncing = false,
                    activeDevice = reg,
                    lastSnapshot = snapshot,
                    lastSyncSummary = summaryText,
                    pendingBufferCount = store.pendingCount(),
                    statusMessage = summaryText
                )
                refreshDashboard()
            } catch (e: Exception) {
                _ui.value = _ui.value.copy(
                    isSyncing = false,
                    connectionState = WearableConnectionState.DISCONNECTED,
                    errorMessage = e.message ?: "Sync failed"
                )
            }
        }
    }

    fun flushPendingBuffer() {
        viewModelScope.launch {
            val sess = _ui.value.session ?: return@launch
            val dev = _ui.value.activeDevice ?: return@launch
            val pending = store.getPendingBatch(dev.backendDeviceId)
            if (pending.isEmpty()) {
                _ui.value = _ui.value.copy(statusMessage = "All local measurements are already uploaded.")
                return@launch
            }
            try {
                val res = api.uploadTelemetryBatch(sess, dev, pending.map { it.measurement }, dev.batteryPct, "disconnected")
                store.markSynced(pending.map { it.id })
                val msg = "Uploaded ${res.optInt("records_inserted", 0)} buffered readings at ${Instant.now()}"
                store.setLastSyncSummary(msg)
                _ui.value = _ui.value.copy(
                    pendingBufferCount = store.pendingCount(),
                    lastSyncSummary = msg,
                    statusMessage = msg,
                    errorMessage = null
                )
                refreshDashboard()
            } catch (e: Exception) {
                store.incrementRetry(pending.map { it.id })
                _ui.value = _ui.value.copy(errorMessage = "Upload failed (kept safely in offline queue): ${e.message}")
            }
        }
    }

    fun revokeActiveDevice() {
        viewModelScope.launch {
            val sess = _ui.value.session ?: return@launch
            val dev = _ui.value.activeDevice ?: return@launch
            try {
                api.revokeDevice(sess, dev.backendDeviceId)
                store.saveActiveDevice(null)
                _ui.value = _ui.value.copy(
                    activeDevice = null,
                    connectionState = WearableConnectionState.DISCONNECTED,
                    statusMessage = "Device disconnected and revoked."
                )
                refreshDashboard()
            } catch (e: Exception) {
                _ui.value = _ui.value.copy(errorMessage = e.message)
            }
        }
    }

    fun submitCheckin(
        feelingScore: Int,
        symptoms: List<String>,
        medicationTaken: Boolean,
        callbackRequested: Boolean,
        callbackReason: String?,
        notes: String
    ) {
        viewModelScope.launch {
            val sess = _ui.value.session ?: return@launch
            _ui.value = _ui.value.copy(errorMessage = null, statusMessage = "Sending check-in...")
            try {
                api.submitCheckin(sess, feelingScore, symptoms, medicationTaken, callbackRequested, callbackReason, notes)
                _ui.value = _ui.value.copy(
                    statusMessage = if (callbackRequested) {
                        "Callback request sent to your care team!"
                    } else {
                        "Daily check-in saved."
                    }
                )
                refreshDashboard()
            } catch (e: Exception) {
                _ui.value = _ui.value.copy(errorMessage = e.message)
            }
        }
    }

    fun updateSharingAndMonitoring(
        consentGranted: Boolean,
        shareHr: Boolean,
        shareSpo2: Boolean,
        shareSteps: Boolean,
        shareSleep: Boolean,
        shareCheckins: Boolean,
        monitoringStatus: String? = null
    ) {
        viewModelScope.launch {
            val sess = _ui.value.session ?: return@launch
            val prefs = mapOf(
                "heart_rate" to shareHr,
                "spo2" to shareSpo2,
                "steps" to shareSteps,
                "sleep" to shareSleep,
                "checkins" to shareCheckins
            )
            try {
                val res = api.updateConsent(sess, consentGranted, prefs, monitoringStatus)
                val updated = sess.copy(
                    status = res.optString("status", monitoringStatus ?: sess.status),
                    consentGranted = consentGranted,
                    shareHr = shareHr,
                    shareSpo2 = shareSpo2,
                    shareSteps = shareSteps,
                    shareSleep = shareSleep,
                    shareCheckins = shareCheckins
                )
                store.saveSession(updated)
                if (updated.status == "active" && consentGranted) {
                    BackgroundSyncWorker.schedulePeriodicSync(getApplication())
                } else {
                    BackgroundSyncWorker.cancelPeriodicSync(getApplication())
                }
                _ui.value = _ui.value.copy(
                    session = updated,
                    statusMessage = "Privacy settings updated (${updated.status})."
                )
                refreshDashboard()
            } catch (e: Exception) {
                _ui.value = _ui.value.copy(errorMessage = e.message)
            }
        }
    }

    fun signOutLocal() {
        BackgroundSyncWorker.cancelPeriodicSync(getApplication())
        store.clearSession()
        _ui.value = _ui.value.copy(session = null, activeDevice = null, dashboardJson = null, statusMessage = "Signed out.")
    }

    fun refreshDashboard() {
        viewModelScope.launch {
            val sess = _ui.value.session ?: return@launch
            try {
                val dash = api.fetchPatientDashboard(sess)
                _ui.value = _ui.value.copy(dashboardJson = dash)
            } catch (_: Exception) {
            }
        }
    }
}
