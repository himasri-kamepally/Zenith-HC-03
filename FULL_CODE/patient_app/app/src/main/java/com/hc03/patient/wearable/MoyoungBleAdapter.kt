package com.hc03.patient.wearable

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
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
import android.os.ParcelUuid
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap

class MoyoungBleAdapter(private val context: Context) : WearableAdapter {
    override val adapterType: AdapterType = AdapterType.MOYOUNG_BLE
    override val displayName: String = "MoYoung / Fire-Boltt BLE"

    private val bluetoothManager: BluetoothManager? =
        context.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager

    private fun hasBlePermissions(): Boolean {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            ContextCompat.checkSelfPermission(context, android.Manifest.permission.BLUETOOTH_SCAN) ==
                PackageManager.PERMISSION_GRANTED &&
                ContextCompat.checkSelfPermission(context, android.Manifest.permission.BLUETOOTH_CONNECT) ==
                PackageManager.PERMISSION_GRANTED
        } else {
            ContextCompat.checkSelfPermission(context, android.Manifest.permission.ACCESS_FINE_LOCATION) ==
                PackageManager.PERMISSION_GRANTED
        }
    }

    override suspend fun checkAvailability(): Pair<Boolean, String> {
        val adapter = bluetoothManager?.adapter ?: return false to "No Bluetooth hardware on this device."
        if (!adapter.isEnabled) return false to "Bluetooth is turned off. Please enable Bluetooth."
        if (!hasBlePermissions()) return false to "Nearby Bluetooth permissions are required to scan and connect."
        return true to "Bluetooth LE ready for MoYoung/Fire-Boltt watches."
    }

    @SuppressLint("MissingPermission")
    override suspend fun discover(timeoutMs: Long): List<DiscoveredWearable> = withContext(Dispatchers.Main) {
        val (ok, _) = checkAvailability()
        if (!ok) return@withContext emptyList()
        val scanner = bluetoothManager?.adapter?.bluetoothLeScanner ?: return@withContext emptyList()

        val found = ConcurrentHashMap<String, DiscoveredWearable>()
        val nameKeywords = listOf("fb ", "fire", "boltt", "bsw", "hulk", "moy", "dafit")

        // Include compatible already-bonded or GATT-connected wearables (e.g. watches that stop
        // advertising once bonded in Android Bluetooth or connected to a companion service).
        val connectedGatt = try {
            bluetoothManager?.getConnectedDevices(BluetoothProfile.GATT).orEmpty()
        } catch (_: Exception) {
            emptyList()
        }
        val bonded = try {
            bluetoothManager?.adapter?.bondedDevices.orEmpty()
        } catch (_: Exception) {
            emptySet()
        }
        for (dev in (connectedGatt + bonded)) {
            val devName = dev.name ?: ""
            val lower = devName.lowercase()
            if (nameKeywords.any { lower.contains(it) }) {
                val tag = if (connectedGatt.any { it.address == dev.address }) "Connected" else "Paired on phone"
                found[dev.address] = DiscoveredWearable(
                    adapterType = AdapterType.MOYOUNG_BLE,
                    name = "$devName ($tag)",
                    identifier = dev.address,
                    rssi = null,
                    advertisedServices = listOf("0000feea-0000-1000-8000-00805f9b34fb"),
                    isCompatibleCandidate = true,
                    provenance = Provenance.HARDWARE_TEST
                )
            }
        }

        val cb = object : ScanCallback() {
            override fun onScanResult(callbackType: Int, result: ScanResult) {
                val dev = result.device ?: return
                val rec = result.scanRecord
                val name = rec?.deviceName ?: dev.name ?: ""
                val svcUuids = rec?.serviceUuids?.map { it.uuid.toString().lowercase() } ?: emptyList()
                val hasFeeaUuid = svcUuids.any { it.contains("feea") }
                val hasFeeaData = rec?.getServiceData(ParcelUuid(MoyoungProtocol.UUID_SERVICE_MOYOUNG)) != null
                val hasMoyoungMfg = rec?.getManufacturerSpecificData(MoyoungProtocol.MANUFACTURER_ID_MOYOUNG) != null
                val nameLower = name.lowercase()
                val nameMatch = nameKeywords.any { nameLower.contains(it) }

                if (hasFeeaUuid || hasFeeaData || hasMoyoungMfg || nameMatch) {
                    val label = name.ifBlank { "MoYoung Compatible Watch" }
                    found[dev.address] = DiscoveredWearable(
                        adapterType = AdapterType.MOYOUNG_BLE,
                        name = label,
                        identifier = dev.address,
                        rssi = result.rssi,
                        advertisedServices = svcUuids,
                        isCompatibleCandidate = true,
                        provenance = Provenance.HARDWARE_TEST
                    )
                }
            }
        }

        val settings = ScanSettings.Builder()
            .setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY)
            .build()
        scanner.startScan(null, settings, cb)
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
        val (ok, msg) = checkAvailability()
        if (!ok) throw IllegalStateException(msg)
        val adapter: BluetoothAdapter = bluetoothManager?.adapter ?: throw IllegalStateException("Bluetooth unavailable")
        val btDevice: BluetoothDevice = adapter.getRemoteDevice(target.identifier)

        onStateChanged(WearableConnectionState.CONNECTING, "Connecting to ${target.name}...")

        val connectedReady = CompletableDeferred<Boolean>()
        val servicesReady = CompletableDeferred<Boolean>()
        val mtuReady = CompletableDeferred<Int>()
        var readWaiter: CompletableDeferred<ByteArray?>? = null
        var descriptorWaiter: CompletableDeferred<Boolean>? = null
        var writeWaiter: CompletableDeferred<Boolean>? = null

        var activeMtu = 23
        var firmwareRev: String? = null
        var mfgName: String? = null
        var batteryPct: Int? = null
        var liveSteps: MoyoungProtocol.StepsSummary? = null
        var pastYesterdaySteps: MoyoungProtocol.StepsSummary? = null
        var spo2OnDemandReading: Int? = null
        val hr5MinBuckets = mutableMapOf<Int, List<MoyoungProtocol.Hr5MinSample>>()
        val spotHrRecords = mutableListOf<MoyoungProtocol.SpotRecord>()
        val spotSpo2Records = mutableListOf<MoyoungProtocol.SpotRecord>()
        val reassembler = MoyoungProtocol.PacketReassembler()
        var spo2SignalDeferred: CompletableDeferred<Int?>? = null
        var disconnectedUnexpectedly = false

        val gattCallback = object : BluetoothGattCallback() {
            override fun onConnectionStateChange(gatt: BluetoothGatt, status: Int, newState: Int) {
                if (newState == BluetoothProfile.STATE_CONNECTED && status == BluetoothGatt.GATT_SUCCESS) {
                    onStateChanged(WearableConnectionState.CONNECTED, "Connected; requesting MTU")
                    if (!connectedReady.isCompleted) connectedReady.complete(true)
                    gatt.requestMtu(247)
                } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                    disconnectedUnexpectedly = !connectedReady.isCompleted
                    if (!connectedReady.isCompleted) connectedReady.complete(false)
                    if (!servicesReady.isCompleted) servicesReady.complete(false)
                    if (!mtuReady.isCompleted) mtuReady.complete(activeMtu)
                    onStateChanged(WearableConnectionState.DISCONNECTED, "Disconnected (status=$status)")
                }
            }

            override fun onMtuChanged(gatt: BluetoothGatt, mtu: Int, status: Int) {
                if (status == BluetoothGatt.GATT_SUCCESS) activeMtu = mtu
                if (!mtuReady.isCompleted) mtuReady.complete(activeMtu)
                gatt.discoverServices()
            }

            override fun onServicesDiscovered(gatt: BluetoothGatt, status: Int) {
                if (!servicesReady.isCompleted) {
                    servicesReady.complete(status == BluetoothGatt.GATT_SUCCESS)
                }
            }

            @Deprecated("Deprecated in Java")
            override fun onCharacteristicRead(
                gatt: BluetoothGatt,
                characteristic: BluetoothGattCharacteristic,
                status: Int
            ) {
                @Suppress("DEPRECATION")
                val bytes = if (status == BluetoothGatt.GATT_SUCCESS) characteristic.value else null
                readWaiter?.complete(bytes)
            }

            override fun onCharacteristicRead(
                gatt: BluetoothGatt,
                characteristic: BluetoothGattCharacteristic,
                value: ByteArray,
                status: Int
            ) {
                readWaiter?.complete(if (status == BluetoothGatt.GATT_SUCCESS) value else null)
            }

            override fun onDescriptorWrite(gatt: BluetoothGatt, descriptor: BluetoothGattDescriptor, status: Int) {
                descriptorWaiter?.complete(status == BluetoothGatt.GATT_SUCCESS)
            }

            override fun onCharacteristicWrite(
                gatt: BluetoothGatt,
                characteristic: BluetoothGattCharacteristic,
                status: Int
            ) {
                writeWaiter?.complete(status == BluetoothGatt.GATT_SUCCESS)
            }

            @Deprecated("Deprecated in Java")
            override fun onCharacteristicChanged(
                gatt: BluetoothGatt,
                characteristic: BluetoothGattCharacteristic
            ) {
                @Suppress("DEPRECATION")
                val bytes = characteristic.value ?: return
                handleNotifyBytes(characteristic.uuid, bytes)
            }

            override fun onCharacteristicChanged(
                gatt: BluetoothGatt,
                characteristic: BluetoothGattCharacteristic,
                value: ByteArray
            ) {
                handleNotifyBytes(characteristic.uuid, value)
            }

            private fun handleNotifyBytes(uuid: UUID, bytes: ByteArray) {
                when (uuid) {
                    MoyoungProtocol.UUID_CHAR_BATTERY -> {
                        MoyoungProtocol.decodeBatteryByte(bytes)?.let { batteryPct = it.first }
                    }
                    MoyoungProtocol.UUID_CHAR_STEPS -> {
                        MoyoungProtocol.decodeSteps9Bytes(bytes)?.let { liveSteps = it }
                    }
                    MoyoungProtocol.UUID_CHAR_NOTIFY -> {
                        for (frame in reassembler.feed(bytes)) {
                            when (frame.cmd) {
                                0x33 -> {
                                    MoyoungProtocol.decodePastSteps33(frame.payload)?.let { (arg, sum) ->
                                        if (arg == 1) pastYesterdaySteps = sum
                                    }
                                }
                                0x35 -> {
                                    MoyoungProtocol.decodeHr5MinPacket(frame.payload)?.let { (pktIdx, samples) ->
                                        hr5MinBuckets[pktIdx] = samples
                                    }
                                }
                                0xAB -> {
                                    MoyoungProtocol.decodeAbHistory(frame.payload)?.let { (kind, recs) ->
                                        if (kind == 0) {
                                            spotHrRecords.clear()
                                            spotHrRecords.addAll(recs)
                                        } else if (kind == 2) {
                                            spotSpo2Records.clear()
                                            spotSpo2Records.addAll(recs)
                                        }
                                    }
                                }
                                0x6B -> {
                                    val spo2 = MoyoungProtocol.decodeSpo2Trigger(frame.payload)
                                    if (spo2 != null) {
                                        spo2OnDemandReading = spo2
                                        spo2SignalDeferred?.complete(spo2)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        val gatt = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            btDevice.connectGatt(context, false, gattCallback, BluetoothDevice.TRANSPORT_LE)
        } else {
            @Suppress("DEPRECATION")
            btDevice.connectGatt(context, false, gattCallback)
        }

        try {
            val isConn = withTimeoutOrNull(18_000L) { connectedReady.await() } ?: false
            if (!isConn) {
                throw IllegalStateException(
                    if (disconnectedUnexpectedly) "Watch disconnected during handshake. Ensure watch is disconnected from Da Fit app and awake."
                    else "Timed out connecting to ${target.name}. Keep watch close and disconnected from phone companion app."
                )
            }
            val mtuResult = withTimeoutOrNull(5_000L) { mtuReady.await() }
            if (mtuResult == null && !servicesReady.isCompleted) {
                gatt.discoverServices()
            }
            val svcOk = withTimeoutOrNull(10_000L) { servicesReady.await() } ?: false
            if (!svcOk) throw IllegalStateException("GATT service discovery failed.")

            onStateChanged(WearableConnectionState.SYNCING, "Reading watch status & historical telemetry...")

            suspend fun readChar(serviceUuid: UUID, charUuid: UUID): ByteArray? {
                val ch = gatt.getService(serviceUuid)?.getCharacteristic(charUuid) ?: return null
                val def = CompletableDeferred<ByteArray?>()
                readWaiter = def
                @Suppress("DEPRECATION")
                val okRead = gatt.readCharacteristic(ch)
                if (!okRead) return null
                return withTimeoutOrNull(4_000L) { def.await() }
            }

            suspend fun enableNotify(serviceUuid: UUID, charUuid: UUID): Boolean {
                val ch = gatt.getService(serviceUuid)?.getCharacteristic(charUuid) ?: return false
                gatt.setCharacteristicNotification(ch, true)
                val desc = ch.getDescriptor(MoyoungProtocol.UUID_CCCD) ?: return false
                val def = CompletableDeferred<Boolean>()
                descriptorWaiter = def
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    gatt.writeDescriptor(desc, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE)
                } else {
                    @Suppress("DEPRECATION")
                    desc.value = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                    @Suppress("DEPRECATION")
                    gatt.writeDescriptor(desc)
                }
                return withTimeoutOrNull(3_000L) { def.await() } ?: false
            }

            suspend fun writeCmd(cmd: Byte, payload: ByteArray = ByteArray(0)) {
                val ch = gatt.getService(MoyoungProtocol.UUID_SERVICE_MOYOUNG)
                    ?.getCharacteristic(MoyoungProtocol.UUID_CHAR_WRITE) ?: return
                val pkt = MoyoungProtocol.buildPacket(cmd, payload, mtu = activeMtu)
                val def = CompletableDeferred<Boolean>()
                writeWaiter = def
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    gatt.writeCharacteristic(ch, pkt, BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE)
                } else {
                    @Suppress("DEPRECATION")
                    ch.writeType = BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE
                    @Suppress("DEPRECATION")
                    ch.value = pkt
                    @Suppress("DEPRECATION")
                    gatt.writeCharacteristic(ch)
                }
                withTimeoutOrNull(2_000L) { def.await() }
                delay(280L)
            }

            readChar(MoyoungProtocol.UUID_SERVICE_DEVICE_INFO, MoyoungProtocol.UUID_CHAR_MFG)?.let {
                mfgName = it.toString(Charsets.UTF_8).trim('\u0000')
            }
            readChar(MoyoungProtocol.UUID_SERVICE_DEVICE_INFO, MoyoungProtocol.UUID_CHAR_SW_REV)?.let {
                firmwareRev = it.toString(Charsets.UTF_8).trim('\u0000')
            }
            readChar(MoyoungProtocol.UUID_SERVICE_BATTERY, MoyoungProtocol.UUID_CHAR_BATTERY)?.let {
                MoyoungProtocol.decodeBatteryByte(it)?.let { b -> batteryPct = b.first }
            }
            readChar(MoyoungProtocol.UUID_SERVICE_MOYOUNG, MoyoungProtocol.UUID_CHAR_STEPS)?.let {
                MoyoungProtocol.decodeSteps9Bytes(it)?.let { s -> liveSteps = s }
            }

            enableNotify(MoyoungProtocol.UUID_SERVICE_MOYOUNG, MoyoungProtocol.UUID_CHAR_NOTIFY)
            enableNotify(MoyoungProtocol.UUID_SERVICE_MOYOUNG, MoyoungProtocol.UUID_CHAR_STEPS)
            enableNotify(MoyoungProtocol.UUID_SERVICE_BATTERY, MoyoungProtocol.UUID_CHAR_BATTERY)

            // Read-only verified queries
            writeCmd(MoyoungProtocol.CMD_GOAL_STEP)
            writeCmd(MoyoungProtocol.CMD_TIMING_HR_SETTING)
            writeCmd(MoyoungProtocol.CMD_PAST_STEPS_SLEEP, byteArrayOf(0x01))
            for (idx in 0..7) {
                writeCmd(MoyoungProtocol.CMD_PAST_HR_5MIN, byteArrayOf(idx.toByte()))
            }
            writeCmd(MoyoungProtocol.CMD_HISTORY_SPOT, byteArrayOf(0x00)) // Spot HR history
            writeCmd(MoyoungProtocol.CMD_HISTORY_SPOT, byteArrayOf(0x02)) // Spot SpO2 history

            if (triggerOnDemandSpo2) {
                onStateChanged(WearableConnectionState.SYNCING, "Measuring on-demand blood oxygen (keep watch snug ~15s)...")
                val sig = CompletableDeferred<Int?>()
                spo2SignalDeferred = sig
                writeCmd(MoyoungProtocol.CMD_TRIGGER_SPO2, byteArrayOf(0x00))
                withTimeoutOrNull(22_000L) { sig.await() }
                writeCmd(MoyoungProtocol.CMD_TRIGGER_SPO2, byteArrayOf(0xFF.toByte()))
            } else {
                delay(1_200L)
            }

            val nowIso = DateTimeFormatter.ISO_INSTANT.format(Instant.now().atOffset(ZoneOffset.UTC))
            val measurements = mutableListOf<TelemetryMeasurement>()
            val caps = mutableListOf<WearableCapability>()

            if (batteryPct != null) {
                caps.add(WearableCapability.BATTERY)
                measurements.add(
                    TelemetryMeasurement(
                        sourceAdapter = AdapterType.MOYOUNG_BLE,
                        measurementType = "battery_pct",
                        valueNum = batteryPct!!.toDouble(),
                        unit = "%",
                        measuredAtIso = nowIso,
                        qualityStatus = "good",
                        sourceRecordId = "moy-batt-${target.identifier}-$nowIso",
                        provenance = Provenance.HARDWARE_TEST
                    )
                )
            }
            liveSteps?.let { s ->
                caps.add(WearableCapability.LIVE_STEPS)
                measurements.add(
                    TelemetryMeasurement(
                        sourceAdapter = AdapterType.MOYOUNG_BLE,
                        measurementType = "steps",
                        valueNum = s.steps.toDouble(),
                        unit = "count",
                        measuredAtIso = nowIso,
                        qualityStatus = "good",
                        sourceRecordId = "moy-steps-today-${LocalDate.now()}-${s.steps}",
                        provenance = Provenance.HARDWARE_TEST
                    )
                )
            }
            pastYesterdaySteps?.let { s ->
                caps.add(WearableCapability.STEP_HISTORY)
                val yIso = LocalDate.now().minusDays(1).atTime(23, 55).atZone(ZoneId.systemDefault()).toInstant().toString()
                measurements.add(
                    TelemetryMeasurement(
                        sourceAdapter = AdapterType.MOYOUNG_BLE,
                        measurementType = "steps",
                        valueNum = s.steps.toDouble(),
                        unit = "count",
                        measuredAtIso = yIso,
                        qualityStatus = "good",
                        sourceRecordId = "moy-steps-yest-${LocalDate.now().minusDays(1)}",
                        provenance = Provenance.HARDWARE_TEST
                    )
                )
            }
            if (hr5MinBuckets.isNotEmpty()) {
                caps.add(WearableCapability.HEART_RATE_HISTORY_5MIN)
                val today = LocalDate.now()
                hr5MinBuckets.forEach { (pktIdx, samples) ->
                    val daysAgo = pktIdx / 4
                    val startHour = (pktIdx % 4) * 6
                    val dayDate = today.minusDays(daysAgo.toLong())
                    samples.forEach { sample ->
                        val totalMin = startHour * 60 + sample.intervalIndex * 5
                        val ts = dayDate.atStartOfDay().plusMinutes(totalMin.toLong()).atZone(ZoneId.systemDefault()).toInstant()
                        val iso = DateTimeFormatter.ISO_INSTANT.format(ts)
                        measurements.add(
                            TelemetryMeasurement(
                                sourceAdapter = AdapterType.MOYOUNG_BLE,
                                measurementType = "heart_rate",
                                valueNum = sample.bpm.toDouble(),
                                unit = "bpm",
                                measuredAtIso = iso,
                                qualityStatus = "good",
                                sourceRecordId = "moy-hr5m-$pktIdx-${sample.intervalIndex}-$iso",
                                provenance = Provenance.HARDWARE_TEST,
                                metadata = mapOf("cadence" to "5min_bucket", "mfg" to (mfgName ?: "MOYOUNG"))
                            )
                        )
                    }
                }
            }
            if (spotHrRecords.isNotEmpty()) {
                caps.add(WearableCapability.HEART_RATE_SPOT_HISTORY)
                spotHrRecords.forEach { r ->
                    measurements.add(
                        TelemetryMeasurement(
                            sourceAdapter = AdapterType.MOYOUNG_BLE,
                            measurementType = "heart_rate",
                            valueNum = r.value.toDouble(),
                            unit = "bpm",
                            measuredAtIso = r.isoUtc,
                            qualityStatus = "good",
                            sourceRecordId = "moy-ab00-${r.timestampSec}",
                            provenance = Provenance.HARDWARE_TEST
                        )
                    )
                }
            }
            if (spotSpo2Records.isNotEmpty()) {
                caps.add(WearableCapability.SPO2_HISTORY)
                spotSpo2Records.forEach { r ->
                    measurements.add(
                        TelemetryMeasurement(
                            sourceAdapter = AdapterType.MOYOUNG_BLE,
                            measurementType = "spo2",
                            valueNum = r.value.toDouble(),
                            unit = "%",
                            measuredAtIso = r.isoUtc,
                            qualityStatus = "good",
                            sourceRecordId = "moy-ab02-${r.timestampSec}",
                            provenance = Provenance.HARDWARE_TEST
                        )
                    )
                }
            }
            spo2OnDemandReading?.let { spo2 ->
                caps.add(WearableCapability.SPO2_ON_DEMAND)
                measurements.add(
                    TelemetryMeasurement(
                        sourceAdapter = AdapterType.MOYOUNG_BLE,
                        measurementType = "spo2",
                        valueNum = spo2.toDouble(),
                        unit = "%",
                        measuredAtIso = nowIso,
                        qualityStatus = "good",
                        sourceRecordId = "moy-6b-$nowIso",
                        provenance = Provenance.HARDWARE_TEST,
                        metadata = mapOf("trigger" to "on_demand")
                    )
                )
            }

            WearableSyncSnapshot(
                adapterType = AdapterType.MOYOUNG_BLE,
                deviceName = target.name,
                deviceIdentifier = target.identifier,
                firmwareVersion = firmwareRev,
                batteryPct = batteryPct,
                capabilities = caps.distinct(),
                measurements = measurements,
                provenance = Provenance.HARDWARE_TEST,
                notes = listOf(
                    "Verified MoYoung V2 (${mfgName ?: "MOYOUNG-V2"}) MTU=$activeMtu.",
                    "Sleep parsing and continuous HR streaming are intentionally not claimed on this firmware."
                )
            )
        } finally {
            try {
                gatt.disconnect()
                gatt.close()
            } catch (_: Exception) {
            }
            onStateChanged(WearableConnectionState.DISCONNECTED, "BLE session closed cleanly")
        }
    }
}
