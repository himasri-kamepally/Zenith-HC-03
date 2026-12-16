package com.hc03.patient.wearable

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap

/**
 * Adapter for standard Bluetooth SIG health GATT services (0x180D HR, 0x1822 PLX, 0x180F Battery).
 * Claims only capabilities actually discovered in the remote GATT table.
 */
class StandardBleSigAdapter(private val context: Context) : WearableAdapter {
    override val adapterType: AdapterType = AdapterType.STANDARD_BLE_SIG
    override val displayName: String = "Standard Bluetooth LE Health"

    companion object {
        val UUID_HR_SERVICE: UUID = UUID.fromString("0000180d-0000-1000-8000-00805f9b34fb")
        val UUID_HR_MEAS: UUID = UUID.fromString("00002a37-0000-1000-8000-00805f9b34fb")
        val UUID_PLX_SERVICE: UUID = UUID.fromString("00001822-0000-1000-8000-00805f9b34fb")
        val UUID_BP_SERVICE: UUID = UUID.fromString("00001810-0000-1000-8000-00805f9b34fb")
        val UUID_BATTERY_SERVICE: UUID = UUID.fromString("0000180f-0000-1000-8000-00805f9b34fb")
        val UUID_BATTERY_LEVEL: UUID = UUID.fromString("00002a19-0000-1000-8000-00805f9b34fb")
        val UUID_CCCD: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
    }

    private val bluetoothManager = context.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager

    override suspend fun checkAvailability(): Pair<Boolean, String> {
        val adapter = bluetoothManager?.adapter ?: return false to "Bluetooth adapter unavailable."
        if (!adapter.isEnabled) return false to "Bluetooth is disabled."
        val okPerm = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            ContextCompat.checkSelfPermission(context, android.Manifest.permission.BLUETOOTH_SCAN) == PackageManager.PERMISSION_GRANTED &&
                ContextCompat.checkSelfPermission(context, android.Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED
        } else {
            ContextCompat.checkSelfPermission(context, android.Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
        }
        return if (okPerm) true to "Standard Bluetooth SIG scanner ready." else false to "Bluetooth permissions missing."
    }

    @SuppressLint("MissingPermission")
    override suspend fun discover(timeoutMs: Long): List<DiscoveredWearable> = withContext(Dispatchers.Main) {
        val (ok, _) = checkAvailability()
        if (!ok) return@withContext emptyList()
        val scanner = bluetoothManager?.adapter?.bluetoothLeScanner ?: return@withContext emptyList()
        val found = ConcurrentHashMap<String, DiscoveredWearable>()

        val cb = object : ScanCallback() {
            override fun onScanResult(callbackType: Int, result: ScanResult) {
                val uuids = result.scanRecord?.serviceUuids?.map { it.uuid } ?: emptyList()
                val matchesSig = uuids.any { it == UUID_HR_SERVICE || it == UUID_PLX_SERVICE || it == UUID_BP_SERVICE }
                if (matchesSig) {
                    val dev = result.device
                    found[dev.address] = DiscoveredWearable(
                        adapterType = AdapterType.STANDARD_BLE_SIG,
                        name = result.scanRecord?.deviceName ?: dev.name ?: "Standard BLE Health Sensor",
                        identifier = dev.address,
                        rssi = result.rssi,
                        advertisedServices = uuids.map { it.toString() },
                        isCompatibleCandidate = true,
                        provenance = Provenance.HARDWARE_TEST
                    )
                }
            }
        }
        scanner.startScan(null, ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), cb)
        delay(timeoutMs)
        try {
            scanner.stopScan(cb)
        } catch (_: Exception) {
        }
        found.values.sortedByDescending { it.rssi ?: -999 }
    }

    @SuppressLint("MissingPermission")
    override suspend fun syncSnapshot(
        target: DiscoveredWearable,
        triggerOnDemandSpo2: Boolean,
        onStateChanged: (WearableConnectionState, String) -> Unit
    ): WearableSyncSnapshot = withContext(Dispatchers.IO) {
        val adapter = bluetoothManager?.adapter ?: throw IllegalStateException("Bluetooth unavailable")
        val dev = adapter.getRemoteDevice(target.identifier)
        val connected = CompletableDeferred<Boolean>()
        val discovered = CompletableDeferred<Boolean>()
        var readWaiter: CompletableDeferred<ByteArray?>? = null
        var batteryPct: Int? = null
        var liveHr: Int? = null

        val gatt = dev.connectGatt(
            context,
            false,
            object : BluetoothGattCallback() {
                override fun onConnectionStateChange(gatt: BluetoothGatt, status: Int, newState: Int) {
                    if (newState == BluetoothProfile.STATE_CONNECTED && status == BluetoothGatt.GATT_SUCCESS) {
                        if (!connected.isCompleted) connected.complete(true)
                        gatt.discoverServices()
                    } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                        if (!connected.isCompleted) connected.complete(false)
                        if (!discovered.isCompleted) discovered.complete(false)
                    }
                }

                override fun onServicesDiscovered(gatt: BluetoothGatt, status: Int) {
                    if (!discovered.isCompleted) discovered.complete(status == BluetoothGatt.GATT_SUCCESS)
                }

                override fun onCharacteristicRead(
                    gatt: BluetoothGatt,
                    characteristic: BluetoothGattCharacteristic,
                    value: ByteArray,
                    status: Int
                ) {
                    readWaiter?.complete(if (status == BluetoothGatt.GATT_SUCCESS) value else null)
                }

                override fun onCharacteristicChanged(
                    gatt: BluetoothGatt,
                    characteristic: BluetoothGattCharacteristic,
                    value: ByteArray
                ) {
                    if (characteristic.uuid == UUID_HR_MEAS && value.size >= 2) {
                        val flags = value[0].toInt() and 0xFF
                        liveHr = if ((flags and 0x01) != 0 && value.size >= 3) {
                            (value[1].toInt() and 0xFF) or ((value[2].toInt() and 0xFF) shl 8)
                        } else {
                            value[1].toInt() and 0xFF
                        }
                    }
                }
            },
            BluetoothDevice.TRANSPORT_LE
        )

        try {
            val okConn = withTimeoutOrNull(12_000L) { connected.await() } ?: false
            if (!okConn) throw IllegalStateException("Failed to connect to standard BLE health device.")
            withTimeoutOrNull(8_000L) { discovered.await() }

            val caps = mutableListOf<WearableCapability>()
            val measurements = mutableListOf<TelemetryMeasurement>()
            val nowIso = DateTimeFormatter.ISO_INSTANT.format(Instant.now().atOffset(ZoneOffset.UTC))

            val battChar = gatt.getService(UUID_BATTERY_SERVICE)?.getCharacteristic(UUID_BATTERY_LEVEL)
            if (battChar != null) {
                val def = CompletableDeferred<ByteArray?>()
                readWaiter = def
                @Suppress("DEPRECATION")
                gatt.readCharacteristic(battChar)
                val b = withTimeoutOrNull(3_000L) { def.await() }
                if (b != null && b.isNotEmpty()) {
                    batteryPct = b[0].toInt() and 0xFF
                    caps.add(WearableCapability.BATTERY)
                }
            }

            val hrChar = gatt.getService(UUID_HR_SERVICE)?.getCharacteristic(UUID_HR_MEAS)
            if (hrChar != null) {
                gatt.setCharacteristicNotification(hrChar, true)
                hrChar.getDescriptor(UUID_CCCD)?.let { d ->
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        gatt.writeDescriptor(d, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE)
                    }
                }
                delay(5_000L)
                liveHr?.let { bpm ->
                    if (bpm in 30..230) {
                        caps.add(WearableCapability.HEART_RATE_LIVE_SIG)
                        measurements.add(
                            TelemetryMeasurement(
                                sourceAdapter = AdapterType.STANDARD_BLE_SIG,
                                measurementType = "heart_rate",
                                valueNum = bpm.toDouble(),
                                unit = "bpm",
                                measuredAtIso = nowIso,
                                qualityStatus = "good",
                                sourceRecordId = "sig-hr-$nowIso",
                                provenance = Provenance.HARDWARE_TEST
                            )
                        )
                    }
                }
            }

            WearableSyncSnapshot(
                adapterType = AdapterType.STANDARD_BLE_SIG,
                deviceName = target.name,
                deviceIdentifier = target.identifier,
                firmwareVersion = null,
                batteryPct = batteryPct,
                capabilities = caps,
                measurements = measurements,
                provenance = Provenance.HARDWARE_TEST,
                notes = listOf("Exposed GATT services inspected dynamically; only verified active SIG profiles claimed.")
            )
        } finally {
            try {
                gatt.disconnect()
                gatt.close()
            } catch (_: Exception) {
            }
        }
    }
}
