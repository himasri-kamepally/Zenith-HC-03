package com.hc03.patient.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val PaperBg = Color(0xFFF7F6F2)
val PaperCard = Color(0xFFFFFFFF)
val PaperSubtle = Color(0xFFF2F0EA)
val DeepTeal = Color(0xFF0F5E59)
val DeepTealSoft = Color(0xFFE6F1F0)
val InkPrimary = Color(0xFF1A1917)
val InkSecondary = Color(0xFF57544E)
val WarnAmber = Color(0xFF8A4408)
val WarnAmberBg = Color(0xFFFDF7EC)
val DangerRed = Color(0xFF9F1C1C)
val DangerRedBg = Color(0xFFFDF2F2)
val OkGreen = Color(0xFF0E6245)
val OkGreenBg = Color(0xFFEEF7F3)

private val Hc03LightColors = lightColorScheme(
    primary = DeepTeal,
    onPrimary = Color.White,
    primaryContainer = DeepTealSoft,
    onPrimaryContainer = DeepTeal,
    background = PaperBg,
    onBackground = InkPrimary,
    surface = PaperCard,
    onSurface = InkPrimary,
    surfaceVariant = PaperSubtle,
    onSurfaceVariant = InkSecondary,
    error = DangerRed,
    errorContainer = DangerRedBg
)

@Composable
fun Hc03PatientTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = Hc03LightColors,
        content = content
    )
}
