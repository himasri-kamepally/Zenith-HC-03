package com.hc03.patient

import com.hc03.patient.wearable.HealthKitContractStub
import com.hc03.patient.wearable.MoyoungProtocol
import com.hc03.patient.wearable.Provenance
import com.hc03.patient.wearable.SyntheticTelemetryAdapter
import com.hc03.patient.wearable.DiscoveredWearable
import com.hc03.patient.wearable.AdapterType
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class MoyoungProtocolTest {

    @Test
    fun testPacketBuildAndSplitReassembly() {
        val pkt = MoyoungProtocol.buildPacket(MoyoungProtocol.CMD_HISTORY_SPOT, byteArrayOf(0x02), mtu = 247)
        assertArrayEquals(byteArrayOf(0xFE.toByte(), 0xEA.toByte(), 0x20, 0x06, 0xAB.toByte(), 0x02), pkt)

        val reasm = MoyoungProtocol.PacketReassembler()
        // Feed garbage prefix + split frame across two BLE notifications
        val part1 = byteArrayOf(0x11, 0xFE.toByte(), 0xEA.toByte(), 0x20, 0x06)
        val part2 = byteArrayOf(0x6B, 0x62)
        assertTrue(reasm.feed(part1).isEmpty())
        val frames = reasm.feed(part2)
        assertEquals(1, frames.size)
        assertEquals(0x6B, frames[0].cmd)
        assertEquals(98, MoyoungProtocol.decodeSpo2Trigger(frames[0].payload))
    }

    @Test
    fun testDecodeStepsBatteryGoalAnd5MinHr() {
        // 18 steps (0x12), 14 m (0x0e), 1 kcal (0x01)
        val stepsBytes = byteArrayOf(0x12, 0x00, 0x00, 0x0E, 0x00, 0x00, 0x01, 0x00, 0x00)
        val s = MoyoungProtocol.decodeSteps9Bytes(stepsBytes)
        assertNotNull(s)
        assertEquals(18, s!!.steps)
        assertEquals(14, s.distanceMeters)
        assertEquals(1, s.caloriesKcal)

        // Goal step 7000 = 0x1B58 -> little endian 58 1B 00 00
        assertEquals(7000, MoyoungProtocol.decodeGoalStep(byteArrayOf(0x58, 0x1B, 0x00, 0x00)))

        // Battery 16% vs charging 116 -> 16%, charging=true
        assertEquals(16 to false, MoyoungProtocol.decodeBatteryByte(byteArrayOf(0x10)))
        assertEquals(16 to true, MoyoungProtocol.decodeBatteryByte(byteArrayOf(116)))

        // 5-min HR packet index 4, sample at slot 2 = 65 bpm
        val hrPayload = ByteArray(73)
        hrPayload[0] = 4
        hrPayload[1 + 2] = 65
        hrPayload[1 + 8] = 63
        val decodedHr = MoyoungProtocol.decodeHr5MinPacket(hrPayload)
        assertNotNull(decodedHr)
        assertEquals(4, decodedHr!!.first)
        assertEquals(2, decodedHr.second.size)
        assertEquals(65, decodedHr.second[0].bpm)
    }

    @Test
    fun testDecodeAbSpotHistorySpo2() {
        // Observed real FB BSW052 payload: 02 01 62 d1 71 f6 6a
        val payload = byteArrayOf(0x02, 0x01, 0x62, 0xD1.toByte(), 0x71, 0xF6.toByte(), 0x6A)
        val res = MoyoungProtocol.decodeAbHistory(payload)
        assertNotNull(res)
        assertEquals(2, res!!.first)
        assertEquals(1, res.second.size)
        assertEquals(98, res.second[0].value)
    }

    @Test
    fun testSyntheticProvenanceIsolationAndHealthKitStub() = runBlocking {
        val hk = HealthKitContractStub()
        val (hkOk, _) = hk.checkAvailability()
        assertFalse(hkOk)

        val synth = SyntheticTelemetryAdapter()
        val snap = synth.syncSnapshot(
            DiscoveredWearable(AdapterType.SYNTHETIC_TELEMETRY, "Synth", "synth-cardiorespiratory-drift", provenance = Provenance.SYNTHETIC)
        )
        assertEquals(Provenance.SYNTHETIC, snap.provenance)
        assertTrue(snap.measurements.isNotEmpty())
        assertTrue(snap.measurements.all { it.provenance == Provenance.SYNTHETIC })
    }
}
