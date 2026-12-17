package com.hc03.patient.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.time.temporal.ChronoUnit
import kotlin.math.roundToInt

internal val Lime = Color(0xFFD9F69B)
internal val Leaf = Color(0xFFBDF05A)
internal val Mist = Color(0xFFEDF3E5)
internal val Sage = Color(0xFF6DB69D)
internal val PanelShape = RoundedCornerShape(20.dp)
internal const val EmergencyHelp = "For an emergency, call your local emergency number. Care-team requests are reviewed during service hours."

internal fun JSONObject?.label(key: String): String? =
    this?.takeUnless { it.isNull(key) }?.optString(key)?.trim()?.takeIf { it.isNotEmpty() }

internal fun JSONArray?.objects(): List<JSONObject> =
    if (this == null) emptyList() else (0 until length()).mapNotNull(::optJSONObject)

internal fun JSONObject?.items(key: String) = this?.optJSONArray(key).objects()
internal fun JSONArray?.labels(): List<String> =
    if (this == null) emptyList() else (0 until length()).mapNotNull { optString(it).takeIf(String::isNotBlank) }

internal fun String.pretty() = replace('_', ' ').replaceFirstChar { it.titlecase() }
internal fun dateOrNull(raw: String?) = runCatching { LocalDate.parse(raw?.take(10)) }.getOrNull()
internal fun timeOrNull(raw: String?) = runCatching { OffsetDateTime.parse(raw).toInstant() }.getOrNull()
internal fun displayDate(raw: String?): String? = dateOrNull(raw)?.format(DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM))
internal fun displayTime(raw: String?): String? =
    timeOrNull(raw)?.atZone(ZoneId.systemDefault())?.format(DateTimeFormatter.ofLocalizedDateTime(FormatStyle.MEDIUM))
        ?: displayDate(raw)

internal fun dayOfJourney(discharge: LocalDate?, today: LocalDate, days: Int): Int? =
    discharge?.let { (ChronoUnit.DAYS.between(it, today) + 1).coerceIn(0, days.toLong() + 1).toInt() }

@Composable
internal fun Page(content: @Composable ColumnScope.() -> Unit) {
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).imePadding().padding(horizontal = 18.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        Spacer(Modifier.height(1.dp))
        content()
        Spacer(Modifier.height(10.dp))
    }
}

@Composable
internal fun Title(title: String, detail: String? = null) {
    Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
        Text(title, style = MaterialTheme.typography.headlineMedium, color = DeepTeal,
            fontWeight = FontWeight.SemiBold, modifier = Modifier.semantics { heading() })
        if (!detail.isNullOrBlank()) Text(detail, color = InkSecondary, style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
internal fun Section(title: String) {
    Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold,
        modifier = Modifier.semantics { heading() })
}

@Composable
internal fun Detail(text: String, color: Color = InkSecondary) {
    Text(text, color = color, style = MaterialTheme.typography.bodyMedium)
}

@Composable
internal fun Panel(
    color: Color = PaperCard,
    content: @Composable ColumnScope.() -> Unit
) {
    Surface(shape = PanelShape, color = color, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(9.dp), content = content)
    }
}

@Composable
internal fun Action(
    label: String, onClick: () -> Unit, icon: ImageVector? = null,
    enabled: Boolean = true, lime: Boolean = false
) {
    Button(
        onClick, Modifier.fillMaxWidth().heightIn(min = 50.dp), enabled = enabled,
        colors = if (lime) ButtonDefaults.buttonColors(containerColor = Lime, contentColor = DeepTeal)
            else ButtonDefaults.buttonColors(),
        shape = RoundedCornerShape(16.dp)
    ) {
        if (icon != null) {
            Icon(icon, null, Modifier.size(20.dp))
            Spacer(Modifier.width(9.dp))
        }
        Text(label, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
internal fun LineItem(icon: ImageVector, title: String, text: String? = null, onClick: (() -> Unit)? = null) {
    val target = if (onClick == null) Modifier else Modifier.clickable(onClick = onClick)
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).then(target).heightIn(min = 54.dp).padding(4.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Box(Modifier.size(34.dp).background(Mist, RoundedCornerShape(11.dp)), contentAlignment = Alignment.Center) {
            Icon(icon, null, Modifier.size(21.dp), tint = DeepTeal)
        }
        Column(Modifier.weight(1f)) {
            Text(title, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyLarge)
            if (!text.isNullOrBlank()) Detail(text)
        }
        if (onClick != null) Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = DeepTeal)
    }
}

@Composable
internal fun LumeraMark(modifier: Modifier = Modifier) {
    Canvas(modifier.size(35.dp)) {
        val w = size.width
        val h = size.height
        drawCircle(Color(0xFFF7E76A), w * .19f, Offset(w * .5f, h * .43f))
        for (ray in 0..6) {
            val angle = Math.toRadians((180 + 30 * ray).toDouble())
            val direction = Offset(kotlin.math.cos(angle).toFloat(), kotlin.math.sin(angle).toFloat())
            val center = Offset(w * .5f, h * .43f)
            drawLine(Color(0xFFDBBC36), center + direction * (w * .23f), center + direction * (w * .30f), 1.dp.toPx())
        }
        drawPath(Path().apply {
            moveTo(0f, h * .76f)
            quadraticTo(w * .28f, h * .47f, w * .52f, h * .80f)
            quadraticTo(w * .23f, h * .69f, 0f, h * .76f)
        }, DeepTeal)
        drawPath(Path().apply {
            moveTo(w * .49f, h * .82f)
            quadraticTo(w * .68f, h * .43f, w, h * .46f)
            quadraticTo(w * .84f, h * .80f, w * .49f, h * .82f)
        }, Color(0xFF43866A))
    }
}

@Composable
internal fun JourneyCard(day: Int?, total: Int, modifier: Modifier = Modifier, title: String? = null) {
    val dayLabel = when {
        day == null -> "Date unavailable"
        day == 0 -> "Starts at discharge"
        day > total -> "$total days elapsed"
        else -> "Day $day of $total"
    }
    Box(modifier.fillMaxWidth().heightIn(min = 174.dp).clip(RoundedCornerShape(25.dp)).background(
        Brush.linearGradient(listOf(Color(0xFF194B4B), Color(0xFF082D30)))
    )) {
        Canvas(Modifier.matchParentSize()) {
            val w = size.width
            val h = size.height
            val sun = Offset(w * .84f, h * .36f)
            drawCircle(Brush.radialGradient(listOf(Color(0xD5FAF18C), Color.Transparent), sun, h * .25f), h * .25f, sun)
            drawCircle(Color(0xFFFFED85), h * .105f, sun)
            drawPath(Path().apply {
                moveTo(0f, h)
                cubicTo(w * .45f, h * .98f, w * .63f, h * .56f, w * .79f, h * .43f)
                quadraticTo(w * .88f, h * .36f, w, h * .46f)
                lineTo(w, h)
                close()
            }, Brush.verticalGradient(listOf(Color(0xFF43867A), Color(0xFF164A49)), h * .35f, h))
            drawPath(Path().apply {
                moveTo(w * .30f, h)
                quadraticTo(w * .52f, h * .81f, w * .68f, h * .80f)
                quadraticTo(w * .81f, h * .65f, w, h * .70f)
                lineTo(w, h)
                close()
            }, Color(0xFF0A3236).copy(alpha = .68f))
            val start = Offset(w * .10f, h * .81f)
            val end = Offset(w * .92f, h * .47f)
            fun point(fraction: Float): Offset = Offset(
                start.x + (end.x - start.x) * fraction,
                start.y + (end.y - start.y) * fraction + h * .05f * kotlin.math.sin(fraction * 7f)
            )
            val track = Path().apply {
                moveTo(start.x, start.y)
                for (index in 1..32) {
                    val p = point(index / 32f)
                    lineTo(p.x, p.y)
                }
            }
            drawPath(track, Lime, style = Stroke(1.6.dp.toPx()))
            for (index in 0..5) drawCircle(Lime, 2.5.dp.toPx(), point(index / 5f))
            day?.let {
                val progress = point(((it - 1f) / (total - 1).coerceAtLeast(1)).coerceIn(0f, 1f))
                drawCircle(DeepTeal, 10.dp.toPx(), progress)
                drawCircle(Lime, 9.dp.toPx(), progress, style = Stroke(2.dp.toPx()))
                drawCircle(Leaf, 5.dp.toPx(), progress)
            }
        }
        Column(Modifier.padding(start = 18.dp, top = 16.dp, end = 18.dp, bottom = 76.dp)) {
            Text("Recovery journey", color = Color.White, fontWeight = FontWeight.Medium)
            Text(title ?: dayLabel, color = Color.White, fontSize = 31.sp, lineHeight = 37.sp, fontWeight = FontWeight.SemiBold)
        }
    }
}

@Composable
internal fun MoodArt(score: Int) {
    Canvas(Modifier.fillMaxWidth().height(119.dp)) {
        val center = Offset(size.width * .5f, size.height * .50f)
        val radius = size.height * .43f
        drawCircle(Brush.linearGradient(listOf(Color(0xFFF0F8DE), Color(0xFFD7EDAC))), radius, center)
        val base = center.y + radius
        drawPath(Path().apply {
            moveTo(center.x - radius * .35f, base)
            quadraticTo(center.x - radius * .9f, base - radius * 1.03f, center.x - radius * 1.65f, base - radius * .75f)
            quadraticTo(center.x - radius * 1.55f, base - radius * .02f, center.x - radius * .35f, base)
        }, Sage)
        drawPath(Path().apply {
            moveTo(center.x + radius * .40f, base)
            quadraticTo(center.x + radius * 1.20f, base - radius * .63f, center.x + radius * 1.72f, base - radius * .53f)
            quadraticTo(center.x + radius * 1.46f, base + radius * .05f, center.x + radius * .40f, base)
        }, Color(0xFFDCEDE2))
        for (side in listOf(-1f, 1f)) {
            val x = center.x + side * radius * .34f
            drawCircle(DeepTeal, 3.dp.toPx(), Offset(x, center.y - radius * .2f))
        }
        val mouth = Path().apply {
            moveTo(center.x - radius * .33f, center.y + radius * .22f)
            quadraticTo(center.x, center.y + radius * when {
                score >= 4 -> .62f
                score in 1..2 -> -.04f
                else -> .22f
            }, center.x + radius * .33f, center.y + radius * .22f)
        }
        drawPath(mouth, DeepTeal, style = Stroke(3.dp.toPx(), cap = androidx.compose.ui.graphics.StrokeCap.Round))
    }
}
