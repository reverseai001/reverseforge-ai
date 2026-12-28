package org.reverseforge.sample.trailunits

import kotlin.math.roundToInt

/** Reference behavior for the pilot: distances rounded to two places, and a walking time estimate. */
class TrailConverter {
    fun milesFromKilometers(kilometers: Double): Double {
        require(kilometers >= 0) { "distance" }
        return round2(kilometers / 1.609344)
    }

    /** One hour for each 5 km, and one more for each 600 m climbed. */
    fun walkingMinutes(kilometers: Double, climbMeters: Int): Int {
        require(kilometers >= 0 && climbMeters >= 0) { "walk" }
        return (kilometers / 5 * 60 + climbMeters / 600.0 * 60).roundToInt()
    }

    private fun round2(value: Double) = (value * 100).roundToInt() / 100.0
}
