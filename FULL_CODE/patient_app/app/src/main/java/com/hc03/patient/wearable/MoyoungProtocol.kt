/*
 * Framing & constants derived from MIT-licensed OpenWrist (Copyright (c) 2026 WatchGesture Contributors)
 * and experimentally verified on physical Fire-Boltt FB BSW052 (firmware MOY-OYX3-2.0.4).
 *
 * MIT Permission Notice preserved for OpenWrist framing/reassembly logic:
 * Permission is hereby granted, free of charge, to any person obtaining a copy of this software
 * and associated documentation files (the "Software"), to deal in the Software without restriction.
 */
package com.hc03.patient.wearable

import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.UUID

object MoyoungProtocol {
    val UUID_SERVICE_MOYOUNG: UUID = UUID.fromString("0000feea-0000-1000-8000-00805f9b34fb")
    val UUID_CHAR_STEPS: UUID = UUID.fromString("0000fee1-0000-1000-8000-00805f9b34fb")
    val UUID_CHAR_WRITE: UUID = UUID.fromString("0000fee2-0000-1000-8000-00805f9b34fb")
    val UUID_CHAR_NOTIFY: UUID = UUID.fromString("0000fee3-0000-1000-8000-00805f9b34fb")

    val UUID_SERVICE_DEVICE_INFO: UUID = UUID.fromString("0000180a-0000-1000-8000-00805f9b34fb")
    val UUID_CHAR_SW_REV: UUID = UUID.fromString("00002a28-0000-1000-8000-00805f9b34fb")
    val UUID_CHAR_MFG: UUID = UUID.fromString("00002a29-0000-1000-8000-00805f9b34fb")

    val UUID_SERVICE_BATTERY: UUID = UUID.fromString("0000180f-0000-1000-8000-00805f9b34fb")
    val UUID_CHAR_BATTERY: UUID = UUID.fromString("00002a19-0000-1000-8000-00805f9b34fb")

    val UUID_CCCD: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")

    const val MANUFACTURER_ID_MOYOUNG = 0xF0EF // 61679

    // Verified read-only opcodes on FB BSW052 (MOY-OYX3-2.0.4)
    const val CMD_GOAL_STEP: Byte = 0x26
    const val CMD_DEVICE_VERSION: Byte = 0x2E
    const val CMD_TIMING_HR_SETTING: Byte = 0x2F
    const val CMD_PAST_STEPS_SLEEP: Byte = 0x33
    const val CMD_PAST_HR_5MIN: Byte = 0x35
    const val CMD_MOVEMENT_WORKOUTS: Byte = 0x37
    const val CMD_STEPS_CATEGORY: Byte = 0x59
    const val CMD_TRIGGER_SPO2: Byte = 0x6B
    const val CMD_HISTORY_SPOT: Byte = 0xAB.toByte()

    data class Frame(val cmd: Int, val payload: ByteArray, val raw: ByteArray)

    data class StepsSummary(val steps: Int, val distanceMeters: Int, val caloriesKcal: Int)

    data class SpotRecord(val value: Int, val timestampSec: Long, val isoUtc: String)

    data class Hr5MinSample(val intervalIndex: Int, val bpm: Int)

    fun buildPacket(cmd: Byte, payload: ByteArray = ByteArray(0), mtu: Int = 247): ByteArray {
        val total = 5 + payload.size
        val b2 = if (mtu <= 20) 0x10 else ((0x20 + (total shr 8)) and 0xFF)
        val b3 = total and 0xFF
        val out = ByteArray(total)
        out[0] = 0xFE.toByte()
        out[1] = 0xEA.toByte()
        out[2] = b2.toByte()
        out[3] = b3.toByte()
        out[4] = cmd
        System.arraycopy(payload, 0, out, 5, payload.size)
        return out
    }

    class PacketReassembler {
        private val buffer = ArrayList<Byte>(256)

        fun feed(fragment: ByteArray): List<Frame> {
            for (b in fragment) buffer.add(b)
            val frames = mutableListOf<Frame>()
            while (buffer.size >= 5) {
                if ((buffer[0].toInt() and 0xFF) != 0xFE || (buffer[1].toInt() and 0xFF) != 0xEA) {
                    buffer.removeAt(0)
                    continue
                }
                val b2 = buffer[2].toInt() and 0xFF
                val b3 = buffer[3].toInt() and 0xFF
                val totalLen = when {
                    b2 == 0x10 -> b3
                    b2 >= 0x20 -> ((b2 - 0x20) shl 8) or b3
                    else -> -1
                }
                if (totalLen < 5) {
                    buffer.removeAt(0)
                    continue
                }
                if (buffer.size < totalLen) break

                val raw = ByteArray(totalLen) { buffer[it] }
                repeat(totalLen) { buffer.removeAt(0) }
                val cmd = raw[4].toInt() and 0xFF
                val payload = raw.copyOfRange(5, totalLen)
                frames.add(Frame(cmd, payload, raw))
            }
            return frames
        }
    }

    fun decodeSteps9Bytes(data: ByteArray): StepsSummary? {
        if (data.size != 9) return null
        val steps = uint24Le(data, 0)
        val dist = uint24Le(data, 3)
        val kcal = uint24Le(data, 6)
        return StepsSummary(steps, dist, kcal)
    }

    fun decodePastSteps33(payload: ByteArray): Pair<Int, StepsSummary>? {
        if (payload.size != 10) return null
        val arg = payload[0].toInt() and 0xFF
        val summary = decodeSteps9Bytes(payload.copyOfRange(1, 10)) ?: return null
        return arg to summary
    }

    fun decodeGoalStep(payload: ByteArray): Int? {
        if (payload.size < 4) return null
        return uint32Le(payload, 0).toInt()
    }

    fun decodeBatteryByte(data: ByteArray): Pair<Int, Boolean>? {
        if (data.isEmpty()) return null
        val raw = data[0].toInt() and 0xFF
        return if (raw > 100) (raw - 100).coerceIn(0, 100) to true else raw.coerceIn(0, 100) to false
    }

    /** Decodes 0x35 5-minute HR packet (payload[0]=packetIndex 0..7, payload[1..]=BPM bytes). */
    fun decodeHr5MinPacket(payload: ByteArray): Pair<Int, List<Hr5MinSample>>? {
        if (payload.size < 2) return null
        val pktIdx = payload[0].toInt() and 0xFF
        val out = mutableListOf<Hr5MinSample>()
        for (i in 1 until payload.size) {
            val bpm = payload[i].toInt() and 0xFF
            if (bpm in 30..230) {
                out.add(Hr5MinSample(intervalIndex = i - 1, bpm = bpm))
            }
        }
        return pktIdx to out
    }

    /** Decodes 0xAB 00 (HR spot) and 0xAB 02 (SpO2 spot): [kind, count, (val:u8, ts:u32le)*count]. */
    fun decodeAbHistory(payload: ByteArray): Pair<Int, List<SpotRecord>>? {
        if (payload.size < 2) return null
        val kind = payload[0].toInt() and 0xFF
        val count = payload[1].toInt() and 0xFF
        val recs = mutableListOf<SpotRecord>()
        if (kind == 0 || kind == 2) {
            var idx = 2
            while (idx + 5 <= payload.size && recs.size < count) {
                val value = payload[idx].toInt() and 0xFF
                val ts = uint32Le(payload, idx + 1)
                val iso = DateTimeFormatter.ISO_INSTANT.format(Instant.ofEpochSecond(ts).atOffset(ZoneOffset.UTC))
                recs.add(SpotRecord(value, ts, iso))
                idx += 5
            }
        }
        return kind to recs
    }

    fun decodeSpo2Trigger(payload: ByteArray): Int? {
        if (payload.isEmpty()) return null
        val v = payload[0].toInt() and 0xFF
        return if (v in 50..100) v else null
    }

    private fun uint24Le(b: ByteArray, offset: Int): Int =
        (b[offset].toInt() and 0xFF) or
            ((b[offset + 1].toInt() and 0xFF) shl 8) or
            ((b[offset + 2].toInt() and 0xFF) shl 16)

    private fun uint32Le(b: ByteArray, offset: Int): Long =
        (b[offset].toLong() and 0xFFL) or
            ((b[offset + 1].toLong() and 0xFFL) shl 8) or
            ((b[offset + 2].toLong() and 0xFFL) shl 16) or
            ((b[offset + 3].toLong() and 0xFFL) shl 24)
}
