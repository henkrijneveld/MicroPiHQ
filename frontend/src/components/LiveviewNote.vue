<script setup>
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { t } from '../translations.js'

const props = defineProps({
  geometry: { type: Object, required: true },
  flip: { type: String, default: '' },
})
const key = 'micropihq-liveview-note'
const clamp = (v, min = 0, max = 1) => Math.max(min, Math.min(max, v))

function loadNote() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(key) || 'null')
    if (typeof saved?.text === 'string' && Number.isFinite(saved.cx) && Number.isFinite(saved.cy)) {
      return { text: saved.text.slice(0, 1000), cx: clamp(saved.cx), cy: clamp(saved.cy) }
    }
  } catch (_) {
    // The editor still works without browser storage.
  }
  return { text: '', cx: 0.5, cy: 0.78 }
}

const note = ref(loadNote())
const body = ref(null)
const bodySize = ref({ width: 0, height: 0 })
const fontSize = computed(() => Math.max(12, props.geometry.width * 0.016))
const padding = computed(() => Math.max(4, props.geometry.width * 0.005))
let observer
let drag
let lastSaved = null

function displayedCentre() {
  const g = props.geometry
  const halfX = Math.min(0.5, bodySize.value.width / (2 * g.width))
  const halfY = Math.min(0.5, bodySize.value.height / (2 * g.height))
  return {
    x: clamp(props.flip.includes('h') ? 1 - note.value.cx : note.value.cx, halfX, 1 - halfX),
    y: clamp(props.flip.includes('v') ? 1 - note.value.cy : note.value.cy, halfY, 1 - halfY),
  }
}

const style = computed(() => {
  const g = props.geometry
  const p = displayedCentre()
  return {
    left: g.left + p.x * g.width + 'px',
    top: g.top + p.y * g.height + 'px',
    maxWidth: g.width * 0.85 + 'px',
    '--note-font': fontSize.value + 'px',
    '--note-padding': padding.value + 'px',
    '--note-max-height': props.geometry.height * 0.8 + 'px',
  }
})

function saveNote() {
  const element = body.value
  const g = props.geometry
  if (!element || !g.width || !g.height) return
  const width = Math.min(1, element.offsetWidth / g.width)
  const height = Math.min(1, element.offsetHeight / g.height)
  const centre = displayedCentre()
  const x = props.flip.includes('h') ? 1 - centre.x : centre.x
  const y = props.flip.includes('v') ? 1 - centre.y : centre.y
  const data = JSON.stringify({
    ...note.value,
    box: [clamp(x - width / 2), clamp(y - height / 2), width, height],
    font: fontSize.value / g.width,
    padding: padding.value / g.width,
  })
  if (data === lastSaved) return
  try {
    sessionStorage.setItem(key, data)
    lastSaved = data
  } catch (_) {
    // Storage may be disabled.
  }
}

function updateSize() {
  if (!body.value) return
  bodySize.value = { width: body.value.offsetWidth, height: body.value.offsetHeight }
  saveNote()
}

onMounted(() => {
  observer = new ResizeObserver(updateSize)
  if (body.value) observer.observe(body.value)
  updateSize()
})

onBeforeUnmount(() => observer?.disconnect())
watch(() => [note.value.text, note.value.cx, note.value.cy, props.geometry, props.flip],
  updateSize, { flush: 'post' })

function startDrag(event) {
  if (!event.isPrimary || event.button !== 0) return
  const p = displayedCentre()
  drag = { id: event.pointerId, x: event.clientX, y: event.clientY, cx: p.x, cy: p.y }
  event.currentTarget.setPointerCapture(event.pointerId)
  event.preventDefault()
}

function moveDrag(event) {
  if (drag?.id !== event.pointerId) return
  const g = props.geometry
  const halfX = Math.min(0.5, bodySize.value.width / (2 * g.width))
  const halfY = Math.min(0.5, bodySize.value.height / (2 * g.height))
  const x = clamp(drag.cx + (event.clientX - drag.x) / g.width, halfX, 1 - halfX)
  const y = clamp(drag.cy + (event.clientY - drag.y) / g.height, halfY, 1 - halfY)
  note.value.cx = props.flip.includes('h') ? 1 - x : x
  note.value.cy = props.flip.includes('v') ? 1 - y : y
}

function stopDrag(event) {
  if (drag?.id === event.pointerId) {
    drag = null
    saveNote()
  }
}
</script>

<template>
  <div class="liveview-note" :style="style"
    @pointerdown.stop @pointermove.stop @pointerup.stop @pointercancel.stop @lostpointercapture.stop>
    <div class="note-header" @pointerdown="startDrag" @pointermove="moveDrag"
      @pointerup="stopDrag" @pointercancel="stopDrag" @lostpointercapture="stopDrag">
      <span>{{ t('measurement.note') }}</span>
      <button type="button" :title="t('measurement.clear')"
        :aria-label="t('measurement.clear') + ': ' + t('measurement.note')"
        @pointerdown.stop @click="note.text = ''">×</button>
    </div>
    <div ref="body" class="note-body" :class="{ 'note-empty': !note.text }">
      <div class="note-mirror" aria-hidden="true">{{ note.text || t('measurement.note') }}&#8203;</div>
      <textarea v-model="note.text" rows="1" maxlength="1000" spellcheck="false"
        :placeholder="t('measurement.note')" :aria-label="t('measurement.note')" />
    </div>
  </div>
</template>

<style scoped>
.liveview-note {
  position: absolute; z-index: 1; transform: translate(-50%, -50%);
  width: max-content; color: #000; cursor: default;
}
.note-header {
  position: absolute; left: 0; bottom: 100%; min-width: 100%; box-sizing: border-box;
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  padding: 2px 4px; background: rgb(0 0 0 / 75%); color: white;
  font: 12px sans-serif; cursor: grab; touch-action: none; user-select: none;
  border-radius: 4px 4px 0 0;
}
.note-header:active { cursor: grabbing; }
.note-header button { padding: 0 4px; min-height: 18px; font-size: 13px; }
.note-body {
  position: relative; display: grid; min-width: 0; background: white; color: black;
  max-height: var(--note-max-height); overflow: hidden;
  font: var(--note-font)/1.25 'DejaVu Sans', sans-serif;
  box-sizing: border-box;
}
.note-body.note-empty { min-width: 65px; }
.note-body textarea, .note-mirror {
  grid-area: 1 / 1; font: inherit; letter-spacing: normal;
  padding: var(--note-padding); border: 0; margin: 0; box-sizing: border-box;
  white-space: pre-wrap; overflow-wrap: anywhere; min-width: 0;
}
.note-mirror { visibility: hidden; overflow: hidden; }
.note-body textarea {
  position: absolute; inset: 0; width: 100%; height: 100%; min-height: 0; resize: none; overflow: auto;
  color: black; background: transparent; outline-offset: -2px; touch-action: auto;
}
</style>
