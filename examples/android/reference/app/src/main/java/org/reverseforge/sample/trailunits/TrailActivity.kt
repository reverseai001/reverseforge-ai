package org.reverseforge.sample.trailunits

import android.app.Activity
import android.os.Bundle
import android.widget.TextView

class TrailActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val converter = TrailConverter()
        val lines = listOf(5.0, 10.0, 21.0).map { "$it km = ${converter.milesFromKilometers(it)} mi, ${converter.walkingMinutes(it, 300)} min" }
        setContentView(TextView(this).apply { text = lines.joinToString("\n"); textSize = 22f })
    }
}
