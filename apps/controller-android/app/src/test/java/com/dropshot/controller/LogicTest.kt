package com.dropshot.controller

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LogicTest {
    @Test
    fun parsesWhatThePlayerTypes() {
        assertEquals("192.168.1.20" to 8780, Net.parseAddress("192.168.1.20"))
        assertEquals("192.168.1.20" to 8781, Net.parseAddress(" 192.168.1.20:8781 "))
        assertEquals("192.168.1.20" to 8780, Net.parseAddress("http://192.168.1.20:8780/#pin=123456"))
        assertEquals("dropshot-pc.local" to 8780, Net.parseAddress("dropshot-pc.local"))
        assertNull(Net.parseAddress(""))
        assertNull(Net.parseAddress("192.168.1.20:99999"))
        assertNull(Net.parseAddress("bad host!"))
    }

    @Test
    fun scansOnlyTheOwnSlash24() {
        val hosts = Net.scanCandidates("192.168.1.20", 24)
        assertEquals(253, hosts.size)
        assertEquals("192.168.1.1", hosts.first())
        assertEquals("192.168.1.254", hosts.last())
        assertFalse("192.168.1.20" in hosts)
        assertEquals(253, Net.scanCandidates("10.0.7.9", 16).size)   // a /16 is capped to the /24
        assertTrue(Net.scanCandidates("not an ip", 24).isEmpty())
    }

    @Test
    fun machineRangesMatchThePusunProtocol() {
        assertEquals(1290, MachineSpec.lrRaw(MachineSpec.LR_HOME))
        assertEquals(1600, MachineSpec.udRaw(MachineSpec.UD_HOME))
        assertEquals(2370, MachineSpec.lrRaw(99))
        assertEquals(210, MachineSpec.lrRaw(-3))
        for (i in 0..MachineSpec.LR_STEPS) assertEquals(i, MachineSpec.lrIndex(MachineSpec.lrRaw(i)))
        for (i in 0..MachineSpec.UD_STEPS) assertEquals(i, MachineSpec.udIndex(MachineSpec.udRaw(i)))
        assertEquals(20, MachineSpec.speedKph(1))
        assertEquals(140, MachineSpec.speedKph(13))
        assertEquals(3, MachineSpec.batteryBars(3))
        assertEquals(4, MachineSpec.batteryBars(100))
        assertEquals(2, MachineSpec.batteryBars(50))
    }

    @Test
    fun catalogFillsPlaceholdersAndFallsBackToTheKey() {
        val s = Catalog("en", mapOf("controller.starting" to "Starting {game}…"))
        assertEquals("Starting Practice Mode…", s.t("controller.starting", "game" to "Practice Mode"))
        assertEquals("missing.key", s.t("missing.key"))
        assertEquals("th", Catalog.deviceLanguage("th"))
        assertEquals("en", Catalog.deviceLanguage("fr"))
    }
}
