package org.reverseforge.pilot.hikedesk

import java.math.BigDecimal
import java.math.RoundingMode

/** Written from spec.json. */
object Logic {
    private val KM_PER_MILE = BigDecimal("1.609344")

    fun toMiles(distance: Double): Double {
        require(distance.isFinite() && distance >= 0)
        return BigDecimal(distance).divide(KM_PER_MILE, 2, RoundingMode.HALF_UP).toDouble()
    }

    fun hikeMinutes(distance: Double, climb: Int): Int {
        require(distance.isFinite() && distance >= 0 && climb >= 0)
        val flat = distance * 12
        val uphill = climb / 10.0
        return Math.round(flat + uphill).toInt()
    }

    fun waterPlan(minutes: Int): String {
        require(minutes >= 0)
        val halves = (minutes + 59) / 60
        return "${halves / 2}.${if (halves % 2 == 0) 0 else 5} L"
    }
}
