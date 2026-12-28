package org.reverseforge.sample.trailunits

import org.junit.Assert.assertEquals
import org.junit.Test

/** The documented examples. examples/android/pilot/spec.json uses the same values. */
class ExamplesTest {
    private val converter = TrailConverter()
    @Test fun miles() = listOf(0.0 to 0.0, 5.0 to 3.11, 42.195 to 26.22).forEach { (km, miles) -> assertEquals(miles, converter.milesFromKilometers(km), 1e-9) }
    @Test fun minutes() = listOf(Triple(10.0, 0, 120), Triple(10.0, 600, 180), Triple(7.5, 250, 115)).forEach { (km, climb, minutes) -> assertEquals(minutes, converter.walkingMinutes(km, climb)) }
}
