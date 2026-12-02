<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { language, t } from '../translations.js'
import LiveviewNote from './LiveviewNote.vue'

const props = defineProps({
  image: { type: Object, default: null },
  size: { type: Array, default: null },
  fit: { type: String, required: true },
  offset: { type: Object, required: true },
  flip: { type: String, default: '' },
  fov: { type: Number, default: null },
  unit: { type: String, required: true },
  mode: { type: String, default: 'pan' },
})
const emit = defineEmits(['update:mode', 'calibrate'])
const storageKey = 'micropihq-liveview-measurements'
const colours = ['red', 'blue']
const clamp = (value, min = 0, max = 1) => Math.max(min, Math.min(max, value))

function validPoint(point) {
  return point && [point.x, point.y].every(value => Number.isFinite(value) && value >= 0 && value <= 1)
}

function loadLines() {
  const result = { red: null, blue: null }
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey) || 'null')
    for (const colour of colours) {
      const line = saved?.[colour]
      if (validPoint(line?.a) && validPoint(line?.b)) result[colour] = line
    }
  } catch (_) {
    // Measurements still work when browser storage is unavailable.
  }
  return result
}

const lines = ref(loadLines())
const calibrationOpen = ref(false)
const referenceLength = ref('')
const referenceUnit = ref(props.unit)
const activeMode = computed(() => calibrationOpen.value ? 'green' : props.mode)
const visibleColours = computed(() => calibrationOpen.value ? [...colours, 'green'] : colours)
const geometry = ref(null)
const panel = ref(null)
const panelPosition = ref(null)
let lineDrag = null
let panelDrag = null
let resizeObserver = null

function saveLines() {
  try {
    sessionStorage.setItem(storageKey, JSON.stringify({ red: lines.value.red, blue: lines.value.blue }))
  } catch (_) {
    // Keep measurements in memory while this view is open.
  }
}

const width = computed(() => Number(props.size?.[0]) || 0)
const height = computed(() => Number(props.size?.[1]) || 0)
const ready = computed(() => width.value > 0 && height.value > 0 && !!geometry.value)
const calibrated = computed(() => Number.isFinite(props.fov) && props.fov > 0)
const unit = computed(() => calibrated.value ? props.unit : 'px')

function updateGeometry() {
  const image = props.image
  const area = image?.parentElement
  if (!area || !image.naturalWidth || !image.naturalHeight) {
    geometry.value = null
    return
  }
  const rect = image.getBoundingClientRect()
  const origin = area.getBoundingClientRect()
  geometry.value = rect.width > 0 && rect.height > 0
    ? { left: rect.left - origin.left, top: rect.top - origin.top, width: rect.width, height: rect.height }
    : null
  clampPanel()
}

watch(() => props.image, (image, previous) => {
  resizeObserver?.disconnect()
  previous?.removeEventListener('load', updateGeometry)
  if (image) {
    resizeObserver = new ResizeObserver(updateGeometry)
    resizeObserver.observe(image)
    if (image.parentElement) resizeObserver.observe(image.parentElement)
    image.addEventListener('load', updateGeometry)
  }
  updateGeometry()
}, { immediate: true, flush: 'post' })

watch(() => [props.fit, props.offset.x, props.offset.y, props.flip, props.size], updateGeometry, { flush: 'post' })

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  props.image?.removeEventListener('load', updateGeometry)
})

const svgStyle = computed(() => geometry.value && Object.fromEntries(
  Object.entries(geometry.value).map(([key, value]) => [key, value + 'px']),
))

function displayPoint(point) {
  return {
    x: (props.flip.includes('h') ? 1 - point.x : point.x) * width.value,
    y: (props.flip.includes('v') ? 1 - point.y : point.y) * height.value,
  }
}

function eventPoint(event, rect) {
  const x = clamp((event.clientX - rect.left) / rect.width)
  const y = clamp((event.clientY - rect.top) / rect.height)
  return {
    x: props.flip.includes('h') ? 1 - x : x,
    y: props.flip.includes('v') ? 1 - y : y,
  }
}

// Hit testing uses displayed pixels, not stream pixels.
function distanceToPoint(a, b, rect) {
  return Math.hypot((a.x - b.x) * rect.width, (a.y - b.y) * rect.height)
}

function distanceToLine(point, line, rect) {
  const dx = (line.b.x - line.a.x) * rect.width
  const dy = (line.b.y - line.a.y) * rect.height
  const px = (point.x - line.a.x) * rect.width
  const py = (point.y - line.a.y) * rect.height
  const squared = dx * dx + dy * dy
  const fraction = squared ? clamp((px * dx + py * dy) / squared) : 0
  return Math.hypot(px - fraction * dx, py - fraction * dy)
}

function startLine(event) {
  const colour = activeMode.value
  if (!ready.value || !visibleColours.value.includes(colour) || !event.isPrimary || event.button !== 0 || lineDrag) return
  const rect = event.currentTarget.getBoundingClientRect()
  const point = eventPoint(event, rect)
  const original = lines.value[colour]
  const hit = event.pointerType === 'touch' ? 22 : 12
  let action = 'new'
  if (original) {
    const a = distanceToPoint(point, original.a, rect)
    const b = distanceToPoint(point, original.b, rect)
    if (Math.min(a, b) <= hit) action = a <= b ? 'a' : 'b'
    else if (distanceToLine(point, original, rect) <= hit) action = 'move'
  }
  lineDrag = { pointerId: event.pointerId, colour, action, original, start: point }
  if (action === 'new') lines.value[colour] = { a: point, b: point }
  event.currentTarget.setPointerCapture(event.pointerId)
  event.preventDefault()
}

function moveLine(event) {
  if (!lineDrag || lineDrag.pointerId !== event.pointerId) return
  const { colour, action, original, start } = lineDrag
  const rect = event.currentTarget.getBoundingClientRect()
  if (!rect.width || !rect.height) return
  const point = eventPoint(event, rect)
  if (action === 'move') {
    const dx = clamp(point.x - start.x, -Math.min(original.a.x, original.b.x), 1 - Math.max(original.a.x, original.b.x))
    const dy = clamp(point.y - start.y, -Math.min(original.a.y, original.b.y), 1 - Math.max(original.a.y, original.b.y))
    lines.value[colour] = {
      a: { x: clamp(original.a.x + dx), y: clamp(original.a.y + dy) },
      b: { x: clamp(original.b.x + dx), y: clamp(original.b.y + dy) },
    }
  } else if (action === 'new') {
    lines.value[colour] = { a: start, b: point }
  } else {
    lines.value[colour] = { ...original, [action]: point }
  }
  event.preventDefault()
}

function finishLine(event, cancelled = false) {
  if (!lineDrag || lineDrag.pointerId !== event.pointerId) return
  if (!cancelled) moveLine(event)
  const { colour, original, action } = lineDrag
  const line = lines.value[colour]
  if (cancelled || (action === 'new' && distanceToPoint(line.a, line.b, event.currentTarget.getBoundingClientRect()) < 2)) {
    lines.value[colour] = original
  }
  lineDrag = null
  if (colour !== 'green') saveLines()
}

function clearLine(colour) {
  if (lineDrag) return
  lines.value[colour] = null
  saveLines()
}

function clearAll() {
  if (lineDrag) return
  lines.value.red = null
  lines.value.blue = null
  saveLines()
}

function vector(line) {
  if (!line || !width.value || !height.value) return null
  return {
    x: (line.b.x - line.a.x) * width.value,
    y: (line.b.y - line.a.y) * height.value,
  }
}

function pixelLength(line) {
  const v = vector(line)
  return v ? Math.hypot(v.x, v.y) : null
}

const redPixels = computed(() => pixelLength(lines.value.red))
const bluePixels = computed(() => pixelLength(lines.value.blue))
const calibrationFov = computed(() => {
  const length = Number(referenceLength.value.trim().replace(',', '.'))
  const pixels = pixelLength(lines.value.green)
  if (!ready.value || !(pixels > 0) || !Number.isFinite(length) || length <= 0) return null
  const result = length * width.value / pixels
  return Number.isFinite(result) && result > 0 ? Number(result.toPrecision(8)) : null
})

function cancelCalibration() {
  if (!calibrationOpen.value || lineDrag) return
  calibrationOpen.value = false
  delete lines.value.green
  referenceLength.value = ''
  nextTick(clampPanel)
}

function toggleCalibration() {
  if (lineDrag) return
  if (calibrationOpen.value) {
    if (calibrationFov.value !== null) {
      emit('calibrate', { value: calibrationFov.value, unit: referenceUnit.value })
    }
    cancelCalibration()
  } else {
    if (!ready.value) return
    referenceLength.value = ''
    referenceUnit.value = props.unit
    // Start with a visible, draggable line. Its coordinates are never persisted.
    lines.value.green = { a: { x: 0.25, y: 0.5 }, b: { x: 0.75, y: 0.5 } }
    calibrationOpen.value = true
  }
  nextTick(clampPanel)
}
const ratio = computed(() => redPixels.value !== null && bluePixels.value > 0
  ? 100 * redPixels.value / bluePixels.value : null)

const angle = computed(() => {
  const a = vector(lines.value.red)
  const b = vector(lines.value.blue)
  if (!a || !b || !redPixels.value || !bluePixels.value) return null
  const cosine = Math.abs((a.x * b.x + a.y * b.y) / (redPixels.value * bluePixels.value))
  return Math.acos(clamp(cosine)) * 180 / Math.PI
})

function formatNumber(value, options) {
  return value == null ? '—' : new Intl.NumberFormat(language.value, options).format(value)
}

function formatLength(pixels) {
  if (pixels === null) return '—'
  const value = calibrated.value ? pixels * props.fov / width.value : pixels
  const options = calibrated.value ? { maximumSignificantDigits: 4 } : { maximumFractionDigits: 1 }
  return formatNumber(value, options) + ' ' + unit.value
}

function formatResult(value, suffix) {
  return value == null ? '—' : formatNumber(value, { maximumFractionDigits: 1 }) + suffix
}

const handleRadius = computed(() => geometry.value ? 6.25 * width.value / geometry.value.width : 0)

function boundedPanelPosition(x, y) {
  const element = panel.value
  const area = element?.parentElement
  if (!area) return { x, y }
  return {
    x: clamp(x, 0, Math.max(0, area.clientWidth - element.offsetWidth)),
    y: clamp(y, 0, Math.max(0, area.clientHeight - element.offsetHeight)),
  }
}

function clampPanel() {
  if (panelPosition.value) {
    panelPosition.value = boundedPanelPosition(panelPosition.value.x, panelPosition.value.y)
  }
}

function startPanel(event) {
  if (!event.isPrimary || event.button !== 0 || !panel.value) return
  panelDrag = {
    pointerId: event.pointerId,
    x: event.clientX - panel.value.offsetLeft,
    y: event.clientY - panel.value.offsetTop,
  }
  event.currentTarget.setPointerCapture(event.pointerId)
  event.preventDefault()
}

function movePanel(event) {
  if (!panelDrag || panelDrag.pointerId !== event.pointerId) return
  panelPosition.value = boundedPanelPosition(event.clientX - panelDrag.x, event.clientY - panelDrag.y)
}

function stopPanel(event) {
  if (panelDrag?.pointerId === event.pointerId) panelDrag = null
}
</script>

<template>
  <svg v-if="ready" class="measurement-svg"
    :class="{ 'is-measuring': activeMode !== 'pan' }"
    :style="svgStyle" :viewBox="'0 0 ' + width + ' ' + height"
    preserveAspectRatio="none" aria-hidden="true"
    @pointerdown.stop="startLine" @pointermove.stop="moveLine"
    @pointerup.stop="finishLine($event)" @pointercancel.stop="finishLine($event, true)"
    @lostpointercapture.stop="finishLine($event, true)">
    <template v-for="colour in visibleColours" :key="colour">
      <g v-if="lines[colour]" :class="['measurement-' + colour, { 'inactive-handles': activeMode !== colour }]">
        <line :x1="displayPoint(lines[colour].a).x" :y1="displayPoint(lines[colour].a).y"
          :x2="displayPoint(lines[colour].b).x" :y2="displayPoint(lines[colour].b).y" />
        <circle v-for="endpoint in ['a', 'b']" :key="endpoint"
          :cx="displayPoint(lines[colour][endpoint]).x" :cy="displayPoint(lines[colour][endpoint]).y"
          :r="handleRadius" />
      </g>
    </template>
  </svg>

  <LiveviewNote v-if="ready" :geometry="geometry" :flip="flip" />

  <aside ref="panel" class="measurement-panel"
    :style="panelPosition ? { left: panelPosition.x + 'px', top: panelPosition.y + 'px' } : null"
    @pointerdown.stop @pointermove.stop @pointerup.stop @pointercancel.stop @lostpointercapture.stop>
    <div class="measurement-title" @pointerdown="startPanel" @pointermove="movePanel"
      @pointerup="stopPanel" @pointercancel="stopPanel" @lostpointercapture="stopPanel">
      {{ t('measurement.title') }}
    </div>
    <div class="measurement-buttons" role="group" :aria-label="t('measurement.title')">
      <button v-for="choice in ['pan', ...colours]" :key="choice" type="button"
        :class="'mode-' + choice" :aria-pressed="activeMode === choice"
        :disabled="calibrationOpen || (choice !== 'pan' && !ready)" @click="emit('update:mode', choice)">
        {{ t('measurement.' + choice) }}
      </button>
    </div>
    <div v-for="colour in colours" :key="colour" class="measurement-row">
      <span :class="'value-' + colour">{{ t('measurement.' + colour) }}</span>
      <output :title="formatLength(colour === 'red' ? redPixels : bluePixels)">{{ formatLength(colour === 'red' ? redPixels : bluePixels) }}</output>
      <button type="button" :disabled="!lines[colour]"
        :title="t('measurement.clear') + ': ' + t('measurement.' + colour)"
        :aria-label="t('measurement.clear') + ': ' + t('measurement.' + colour)"
        @click="clearLine(colour)">×</button>
    </div>
    <div class="measurement-row">
      <span>{{ t('measurement.angle') }}</span><output>{{ formatResult(angle, '°') }}</output>
    </div>
    <div class="measurement-row">
      <span>{{ t('measurement.ratio') }}</span><output>{{ formatResult(ratio, '%') }}</output>
    </div>
    <div class="measurement-footer">
      <span :title="calibrated ? 'FOV: ' + formatNumber(fov, { maximumSignificantDigits: 5 }) + ' ' + unit : t('measurement.noFov')">{{ calibrated ? 'FOV: ' + formatNumber(fov, { maximumSignificantDigits: 5 }) + ' ' + unit : t('measurement.noFov') }}</span>
      <button type="button" :disabled="!lines.red && !lines.blue" @click="clearAll">{{ t('measurement.clearAll') }}</button>
    </div>
    <div class="calibration-panel">
      <div class="calibration-heading">
        <span>{{ t('measurement.calibration') }}</span>
        <button type="button" class="cal-button" :aria-pressed="calibrationOpen"
          :disabled="!calibrationOpen && !ready" @click="toggleCalibration">Cal</button>
        <button type="button" class="cal-cancel" :disabled="!calibrationOpen"
          :title="t('measurement.cancelCalibration')" :aria-label="t('measurement.cancelCalibration')"
          @click="cancelCalibration">×</button>
      </div>
      <template v-if="calibrationOpen">
        <label for="calibration-distance">{{ t('measurement.referenceLength') }}</label>
        <div class="calibration-input">
          <input id="calibration-distance" v-model="referenceLength" type="text"
            inputmode="decimal" autocomplete="off" />
          <select v-model="referenceUnit" :aria-label="t('measurement.referenceUnit')">
            <option v-for="choice in ['µm', 'mm', 'cm']" :key="choice" :value="choice">{{ choice }}</option>
          </select>
        </div>
        <div class="calibration-result">
          FOV: {{ calibrationFov === null ? '—' : formatNumber(calibrationFov, { maximumSignificantDigits: 5 }) + ' ' + referenceUnit }}
        </div>
        <small>{{ t('measurement.calibrationHint') }}</small>
      </template>
    </div>
  </aside>
</template>

<style scoped>
.measurement-svg { position: absolute; z-index: 1; pointer-events: none; overflow: hidden; }
.measurement-svg.is-measuring { pointer-events: auto; cursor: crosshair; touch-action: none; }
.measurement-red { color: #ff3030; }
.measurement-blue { color: #397dff; }
.measurement-green { color: #00e640; }
.measurement-svg line { stroke: currentColor; stroke-width: 3; vector-effect: non-scaling-stroke; }
.measurement-svg circle { fill: currentColor; stroke: white; stroke-width: 1; vector-effect: non-scaling-stroke; }
.measurement-svg .inactive-handles circle { fill: #999; }
.measurement-panel {
  position: absolute; top: 12px; left: 12px; z-index: 2; width: 175px; box-sizing: border-box;
  max-width: calc(100% - 24px); padding: 6px; border-radius: 5px;
  background: rgb(0 0 0 / 75%); color: white; cursor: default;
  font-size: 0.85rem; font-variant-numeric: tabular-nums; user-select: none;
}
.measurement-title { font-weight: bold; cursor: grab; padding: 3px 2px 6px; touch-action: none; }
.measurement-title:active { cursor: grabbing; }
.measurement-buttons, .measurement-footer { display: flex; align-items: center; gap: 4px; flex-wrap: nowrap; }
.measurement-buttons { margin-bottom: 5px; }
.measurement-buttons button { flex: 1 1 auto; min-width: 0; }
.measurement-panel button {
  color: #111; background: #f1f1f1; border: 2px solid #777; border-radius: 4px;
  opacity: 1; padding: 3px 4px;
}
.measurement-panel button[aria-pressed='true'] { background: white; border-color: #fff; outline: 1px solid #aaa; }
.measurement-panel .mode-red { color: #bb0000; }
.measurement-panel .mode-blue { color: #0043bb; }
.measurement-panel .mode-pan[aria-pressed='true'] { color: blue; }
.measurement-panel button:disabled { opacity: 0.5; cursor: default; }
.measurement-row { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, auto) 24px; align-items: center; gap: 5px; height: 28px; }
.measurement-row output { text-align: right; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.measurement-row > span { white-space: nowrap; }
.measurement-row button { padding: 0 5px; }
.value-red { color: #ff7575; }
.value-blue { color: #8db2ff; }
.measurement-footer { justify-content: space-between; margin-top: 4px; }
.measurement-footer > span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.measurement-footer button { flex-shrink: 0; }
.calibration-panel { border-top: 1px solid #888; margin-top: 6px; padding-top: 5px; }
.calibration-heading { display: flex; align-items: center; justify-content: space-between; gap: 4px; }
.calibration-heading span { color: #7aff99; margin-right: auto; }
.calibration-heading .cal-cancel { padding: 0 5px; }
.measurement-panel .cal-button[aria-pressed='true'] { background: #d6ffe0; color: #006920; border-color: #00a82e; }
.calibration-panel label { display: block; margin: 4px 0 2px; }
.calibration-input { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px; }
.calibration-input input, .calibration-input select { min-width: 0; width: 100%; font: inherit; box-sizing: border-box; color: #111; background: white; }
.calibration-result { margin: 5px 0 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.calibration-panel small { font-size: 0.75rem; }
@media (max-width: 740px) { .measurement-panel { top: 92px; } }
</style>
