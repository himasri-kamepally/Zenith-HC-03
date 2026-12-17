package com.hc03.patient

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import com.hc03.patient.ui.Hc03PatientTheme
import com.hc03.patient.ui.PatientRootScreen
import com.hc03.patient.ui.PatientViewModel

class MainActivity : ComponentActivity() {
    private val model: PatientViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { Hc03PatientTheme { PatientRootScreen(model) } }
    }
}
