<script setup>
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import NumberStepper from './components/NumberStepper.vue'
import RgbHistogram from './components/RgbHistogram.vue'
import LiveviewMeasurements from './components/LiveviewMeasurements.vue'
import { setCaptureFov } from './capture-session.js'
import mannetjeUrl from '../mannetje.png'
import { language, setLanguage, t } from './translations.js'

const currentPage = ref(window.location.hash === '#files' ? 'files' : window.location.hash === '#liveview' ? 'liveview' : 'camera')
const liveviewPanel = ref(null)
const liveviewImage = ref(null)
const measurementMode = ref('pan')
const liveviewMode = ref('width')
const liveviewOffset = ref({ x: 0, y: 0 })
let liveviewDragStart = null

const PREVIEW_FLIP_STORAGE_KEY = 'micropihq-preview-flip'

function storedPreviewFlip() {
  try {
    return localStorage.getItem(PREVIEW_FLIP_STORAGE_KEY) || ''
  } catch (_) {
    return ''
  }
}

const previewFlip = ref(storedPreviewFlip())

function togglePreviewFlip(axis) {
  const selected = new Set(previewFlip.value)
  if (selected.has(axis)) selected.delete(axis)
  else selected.add(axis)

  previewFlip.value = ['h', 'v'].filter(value => selected.has(value)).join('')

  try {
    localStorage.setItem(PREVIEW_FLIP_STORAGE_KEY, previewFlip.value)
  } catch (_) {
    // The setting still works until the page is reloaded.
  }
}

const status = ref(null)
const error = ref(null)
const previewImage = ref(null)
const pingMs = ref(null)

const exposure = ref(null)
const exposureError = ref(null)
const framerate = ref(null)
const previewResolution = ref(null)
const previewResolutionError = ref(null)
const previewStreamVersion = ref(0)
const whiteBalance = ref(null)
const rgbSample = ref(null)
const saturation = ref(null)
const contrast = ref(null)
const cameraControlBusy = ref(false)
const whiteBalanceBusy = ref(false)
const whiteBalanceError = ref(null)
const saturationBusy = ref(false)
const saturationError = ref(null)
const contrastBusy = ref(false)
const contrastError = ref(null)
const photoBusy = ref(false)
const photoError = ref(null)
const photoName = ref('microscope')
function initialFov() {
  try {
    const stored = JSON.parse(sessionStorage.getItem('micropihq-capture-settings') || 'null')
    return {
      value: typeof stored?.fovValue === 'string' ? stored.fovValue : '',
      unit: ['µm', 'mm', 'cm'].includes(stored?.fovUnit) ? stored.fovUnit : 'mm',
    }
  } catch (_) {
    return { value: '', unit: 'mm' }
  }
}
const storedFov = initialFov()
const fovValue = ref(storedFov.value)
const fovUnit = ref(storedFov.unit)
const captureMode = ref('single')
const photoProgress = ref(null)
const lastSavedFiles = ref([])
const shutdownBusy = ref(false)
const shutdownError = ref(null)
const shuttingDown = ref(false)

const files = ref([])
const filesDirectory = ref(null)
const filesBusy = ref(false)
const filesError = ref(null)

let exposureTimer = null
let whiteBalanceTimer = null
let photoStatusTimer = null
let pingTimer = null
let pingAbortController = null
let pingBusy = false
let cameraControlVersion = 0
let saturationControlVersion = 0
let contrastControlVersion = 0
let captureVersion = 0
const CAMERA_READ_TIMEOUT_MS = 3000
const cameraReads = new Map()

function isHdrMode() {
  return captureMode.value !== 'single'
}

function captureModeLabel(mode = captureMode.value) {
  if (mode === 'hdr3') {
    return 'HDR-3'
  }

  if (mode === 'hdr5') {
    return 'HDR-5'
  }

  return t('capture.single')
}

function formatExposureTime(exposureTimeUs) {
  if (exposureTimeUs == null) {
    return '—'
  }

  if (exposureTimeUs >= 1000) {
    return `${Math.round(exposureTimeUs / 1000)} ms`
  }

  return `${Math.round(exposureTimeUs)} µs`
}

function formatAnalogueGain(gain) {
  return gain == null ? '—' : Number(gain).toFixed(1)
}

function formatDigitalGain(gain) {
  return gain == null ? '—' : Number(gain).toFixed(2)
}

function formatColourGain(gain) {
  if (gain == null) {
    return '—'
  }

  return Number(gain).toFixed(2)
}

function formatSaturation(value) {
  if (value == null) {
    return '—'
  }

  return Number(value).toFixed(2)
}

function formatFileSize(sizeBytes) {
  if (sizeBytes < 1024 * 1024) {
    return `${Math.round(sizeBytes / 1024)} kB`
  }

  return `${(sizeBytes / (1024 * 1024)).toFixed(1)} MB`
}

function formatAebEv(ev) {
  if (ev == null) {
    return ''
  }

  if (ev > 0) {
    return `+${ev} EV`
  }

  return `${ev} EV`
}

function fileOpenUrl(filename) {
  return `/api/files/${encodeURIComponent(filename)}?inline=true`
}

async function openLiveview() {
  window.location.hash = 'liveview'
  await nextTick()
  try {
    await liveviewPanel.value?.requestFullscreen?.()
  } catch (_) {
    // Browsers may deny fullscreen; the full-viewport view still works.
  }
}

async function leaveLiveview() {
  if (document.fullscreenElement) {
    try { await document.exitFullscreen() } catch (_) { /* Return anyway. */ }
  }
  window.location.hash = ''
}

function setLiveviewMode(mode) {
  liveviewMode.value = mode
  liveviewOffset.value = { x: 0, y: 0 }
}

function startLiveviewDrag(event) {
  if (measurementMode.value !== 'pan' || event.button !== 0 || !status.value?.camera?.connected) return
  liveviewDragStart = { x: event.clientX, y: event.clientY, xOffset: liveviewOffset.value.x, yOffset: liveviewOffset.value.y }
  event.currentTarget.setPointerCapture(event.pointerId)
}

function moveLiveviewDrag(event) {
  if (!liveviewDragStart || !liveviewPanel.value) return
  const rect = liveviewPanel.value.getBoundingClientRect()
  const scale = liveviewMode.value === 'width' ? rect.width / 640 : rect.height / 480
  const maxX = Math.max(0, (640 * scale - rect.width) / 2)
  const maxY = Math.max(0, (480 * scale - rect.height) / 2)
  liveviewOffset.value = {
    x: Math.max(-maxX, Math.min(maxX, liveviewDragStart.xOffset + event.clientX - liveviewDragStart.x)),
    y: Math.max(-maxY, Math.min(maxY, liveviewDragStart.yOffset + event.clientY - liveviewDragStart.y)),
  }
}

function endLiveviewDrag() { liveviewDragStart = null }

function showPage(page) {
  window.location.hash = page === 'files' ? 'files' : ''
}

function updateRgbSample(sample) {
  rgbSample.value = sample
}

function applyFovCalibration({ value, unit }) {
  fovValue.value = String(value)
  fovUnit.value = unit
  setCaptureFov(value, unit)
}

function parseFovValue() {
  const text = String(fovValue.value).trim().replace(',', '.')

  if (!text) {
    return null
  }

  const value = Number(text)
  return Number.isFinite(value) ? value : null
}

async function measurePing() {
  if (pingBusy || shuttingDown.value || document.hidden) return

  pingBusy = true
  const controller = new AbortController()
  pingAbortController = controller
  const timeout = setTimeout(() => controller.abort(), 3000)
  const start = performance.now()

  try {
    const response = await fetch('/api/ping', {
      cache: 'no-store',
      signal: controller.signal,
    })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    pingMs.value = Math.round(performance.now() - start)
  } catch (_) {
    pingMs.value = null
  } finally {
    clearTimeout(timeout)
    if (pingAbortController === controller) pingAbortController = null
    pingBusy = false
  }
}

function startPingPolling() {
  if (pingTimer) return
  measurePing()
  pingTimer = setInterval(measurePing, 1000)
}

function stopPingPolling() {
  if (pingTimer) clearInterval(pingTimer)
  pingTimer = null
  pingAbortController?.abort()
  pingAbortController = null
}

// At most one read per endpoint, including post-capture refreshes.
async function readCameraJson(path) {
  if (cameraReads.has(path)) return null

  const controller = new AbortController()
  cameraReads.set(path, controller)
  const timeout = setTimeout(() => controller.abort(), CAMERA_READ_TIMEOUT_MS)
  try {
    const response = await fetch(path, {
      cache: 'no-store',
      signal: controller.signal,
    })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    const result = await response.json()
    return controller.signal.aborted ? null : result
  } catch (error) {
    if (controller.signal.aborted) return null
    throw error
  } finally {
    clearTimeout(timeout)
    if (cameraReads.get(path) === controller) cameraReads.delete(path)
  }
}

function cancelCameraReads(photoStatusOnly = false) {
  for (const [path, controller] of cameraReads) {
    if ((path === '/api/photo/status') === photoStatusOnly) controller.abort()
  }
}

function pollCamera(load) {
  // A transient read failure must not stop subsequent polls.
  load().catch(() => {})
}

function startCameraPolling() {
  if (currentPage.value !== 'camera') return
  if (!exposureTimer) {
    exposureTimer = setInterval(() => pollCamera(loadExposure), 500)
  }

  if (!whiteBalanceTimer) {
    whiteBalanceTimer = setInterval(() => pollCamera(loadWhiteBalance), 1000)
  }
}

function stopCameraPolling() {
  cancelCameraReads()
  if (exposureTimer) {
    clearInterval(exposureTimer)
    exposureTimer = null
  }

  if (whiteBalanceTimer) {
    clearInterval(whiteBalanceTimer)
    whiteBalanceTimer = null
  }
}

async function loadPhotoStatus() {
  if (!photoBusy.value) return
  const version = captureVersion
  try {
    const result = await readCameraJson('/api/photo/status')
    if (result && photoBusy.value && version === captureVersion) photoProgress.value = result
  } catch (_) {
    // The capture request itself determines whether the capture failed.
  }
}

function startPhotoStatusPolling() {
  if (!photoStatusTimer) {
    loadPhotoStatus()
    photoStatusTimer = setInterval(loadPhotoStatus, 250)
  }
}

function stopPhotoStatusPolling() {
  cancelCameraReads(true)
  if (photoStatusTimer) {
    clearInterval(photoStatusTimer)
    photoStatusTimer = null
  }
}

async function getResponseError(response) {
  try {
    const result = await response.json()
    return result.detail || `HTTP ${response.status}`
  } catch (_) {
    return `HTTP ${response.status}`
  }
}

async function runCameraControl(action) {
  cameraControlVersion += 1
  cameraControlBusy.value = true

  try {
    return await action()
  } finally {
    cameraControlBusy.value = false
  }
}

function captureMeasurementLines() {
  const lines = {}
  try {
    const stored = JSON.parse(sessionStorage.getItem('micropihq-liveview-measurements') || 'null')
    for (const colour of ['red', 'blue']) {
      const line = stored?.[colour]
      if (!line) continue
      const points = [line.a, line.b].map(point => [point?.x, point?.y])
      if (points.flat().every(value => Number.isFinite(value) && value >= 0 && value <= 1)) {
        lines[colour] = points
      }
    }
  } catch (_) {
    // Capture is still available if session storage is disabled.
  }
  return lines
}

function captureMeasurementNote() {
  try {
    const note = JSON.parse(sessionStorage.getItem('micropihq-liveview-note') || 'null')
    if (typeof note?.text === 'string' && note.text.trim() && Array.isArray(note.box)) {
      return { text: note.text, box: note.box, font: note.font, padding: note.padding }
    }
  } catch (_) {
    // Capture is still available if session storage is disabled.
  }
  return null
}

async function takePhoto() {
  photoError.value = null
  const fov = parseFovValue()

  if (String(fovValue.value).trim() && (fov == null || fov <= 0)) {
    photoError.value = t('capture.fovPositive')
    return
  }

  const version = ++captureVersion
  photoBusy.value = true
  cancelCameraReads()
  lastSavedFiles.value = []
  photoProgress.value = null
  startPhotoStatusPolling()

  try {
    const response = await fetch('/api/photo', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        name: photoName.value,
        mode: captureMode.value,
        fov_value: fov,
        fov_unit: fov == null ? null : fovUnit.value,
        measurement_lines: captureMeasurementLines(),
        measurement_note: captureMeasurementNote(),
        flip_horizontal: previewFlip.value.includes('h'),
        flip_vertical: previewFlip.value.includes('v'),
      }),
    })

    if (!response.ok) {
      throw new Error(await getResponseError(response))
    }

    const result = await response.json()
    lastSavedFiles.value = result.aeb ? result.filenames : [result.filename]
    if (result.overlay_filename) lastSavedFiles.value.push(result.overlay_filename)
    if (result.overlay_error) {
      photoError.value = t('capture.overlayFailed') + ': ' + result.overlay_error
        + ' · ' + t('capture.saved') + ' ' + lastSavedFiles.value.join(' · ')
    }
  } catch (exc) {
    photoError.value = exc.message
  } finally {
    stopPhotoStatusPolling()
    photoBusy.value = false
    photoProgress.value = null
    // Reconnect after the encoder has been stopped and restarted for capture.
    previewStreamVersion.value += 1
    // Exposure polling also updates FPS; independent reads cannot pile up.
    for (const load of [loadExposure, loadWhiteBalance, loadSaturation, loadContrast]) {
      if (version !== captureVersion || photoBusy.value || currentPage.value !== 'camera') break
      await load().catch(() => {})
    }
  }
}

async function setExposureValue(value) {
  const result = await runCameraControl(async () => {
    const response = await fetch('/api/exposure/value', {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ value }),
    })

    if (!response.ok) {
      throw new Error(await getResponseError(response))
    }

    return response.json()
  })

  exposure.value = {
    ...exposure.value,
    ...result,
  }
}

async function setManualExposureTime(valueMs) {
  const exposureTimeUs = Math.max(1, Math.round(Number(valueMs) * 1000))

  const result = await runCameraControl(async () => {
    const response = await fetch('/api/exposure', {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        auto: false,
        exposure_time_us: exposureTimeUs,
      }),
    })

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`)
    }

    return response.json()
  })

  exposure.value = {
    ...exposure.value,
    ...result,
    auto: false,
  }
}

async function setManualAnalogueGain(gain) {
  exposureError.value = null

  try {
    const result = await runCameraControl(async () => {
      const response = await fetch('/api/exposure', {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ auto: false, analogue_gain: gain }),
      })

      if (!response.ok) {
        throw new Error(await getResponseError(response))
      }

      return response.json()
    })

    exposure.value = {
      ...exposure.value,
      ...result,
      auto: false,
    }
  } catch (exc) {
    exposureError.value = exc.message
  }
}

async function loadExposure() {
  if (
    currentPage.value !== 'camera'
    || photoBusy.value
    || cameraControlBusy.value
    || shuttingDown.value
    || !status.value?.camera?.connected
  ) {
    return
  }

  const requestVersion = cameraControlVersion
  const result = await readCameraJson('/api/exposure')
  if (!result) return

  if (
    currentPage.value !== 'camera'
    || photoBusy.value
    || cameraControlBusy.value
    || shuttingDown.value
    || requestVersion !== cameraControlVersion
  ) {
    return
  }

  exposure.value = result
  if (framerate.value && result.frame_rate_fps != null) {
    framerate.value = {
      ...framerate.value,
      fps: result.frame_rate_fps,
      frame_duration_us: result.frame_duration_us,
    }
  }
}

async function loadPreviewResolution() {
  if (
    !['camera', 'liveview'].includes(currentPage.value)
    || photoBusy.value
    || cameraControlBusy.value
    || shuttingDown.value
    || !status.value?.camera?.connected
  ) return

  const requestVersion = cameraControlVersion
  const result = await readCameraJson('/api/preview/resolution')
  if (result && ['camera', 'liveview'].includes(currentPage.value) && !photoBusy.value
    && !cameraControlBusy.value && !shuttingDown.value && requestVersion === cameraControlVersion) {
    previewResolution.value = result
  }
}

async function setPreviewResolution(resolution) {
  if (!previewResolution.value || resolution === previewResolution.value.resolution) return

  previewResolutionError.value = null
  try {
    const result = await runCameraControl(async () => {
      const response = await fetch('/api/preview/resolution', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ resolution }),
      })
      if (!response.ok) throw new Error(await getResponseError(response))
      return response.json()
    })

    previewResolution.value = result
    // Reconnect the current MJPEG image after camera reconfiguration.
    previewStreamVersion.value += 1
  } catch (exc) {
    previewResolutionError.value = exc.message
  }
}

async function loadFramerate() {
  if (
    currentPage.value !== 'camera'
    || photoBusy.value
    || cameraControlBusy.value
    || shuttingDown.value
    || !status.value?.camera?.connected
  ) {
    return
  }

  const requestVersion = cameraControlVersion
  const result = await readCameraJson('/api/framerate')
  if (result && currentPage.value === 'camera' && !photoBusy.value && !cameraControlBusy.value && !shuttingDown.value && requestVersion === cameraControlVersion) {
    framerate.value = result
  }
}

async function loadWhiteBalance() {
  if (
    currentPage.value !== 'camera'
    || photoBusy.value
    || whiteBalanceBusy.value
    || shuttingDown.value
    || !status.value?.camera?.connected
  ) {
    return
  }

  const result = await readCameraJson('/api/whitebalance')
  if (result && currentPage.value === 'camera' && !photoBusy.value && !whiteBalanceBusy.value && !shuttingDown.value) {
    whiteBalance.value = result
  }
}

async function loadSaturation() {
  if (
    currentPage.value !== 'camera'
    || photoBusy.value
    || saturationBusy.value
    || shuttingDown.value
    || !status.value?.camera?.connected
  ) {
    return
  }

  const requestVersion = saturationControlVersion
  const result = await readCameraJson('/api/saturation')
  if (result && currentPage.value === 'camera' && !photoBusy.value && !saturationBusy.value && !shuttingDown.value && requestVersion === saturationControlVersion) {
    saturation.value = result
  }
}

async function setSaturation(value) {
  if (!saturation.value) {
    return
  }

  saturationControlVersion += 1
  const requestVersion = saturationControlVersion
  saturationBusy.value = true
  saturationError.value = null
  const nextValue = Number(Number(value).toFixed(2))

  try {
    const response = await fetch('/api/saturation', {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ value: nextValue }),
    })

    if (!response.ok) {
      throw new Error(await getResponseError(response))
    }

    const result = await response.json()

    if (requestVersion === saturationControlVersion) {
      saturation.value = result
    }
  } catch (exc) {
    if (requestVersion === saturationControlVersion) {
      saturationError.value = exc.message
    }
  } finally {
    if (requestVersion === saturationControlVersion) {
      saturationBusy.value = false
    }
  }
}

async function loadContrast() {
  if (
    currentPage.value !== 'camera'
    || photoBusy.value
    || contrastBusy.value
    || shuttingDown.value
    || !status.value?.camera?.connected
  ) {
    return
  }

  const requestVersion = contrastControlVersion
  const result = await readCameraJson('/api/contrast')
  if (result && currentPage.value === 'camera' && !photoBusy.value && !contrastBusy.value && !shuttingDown.value && requestVersion === contrastControlVersion) {
    contrast.value = result
  }
}

async function setContrast(value) {
  if (!contrast.value) {
    return
  }

  contrastControlVersion += 1
  const requestVersion = contrastControlVersion
  contrastBusy.value = true
  contrastError.value = null
  const nextValue = Math.max(contrast.value.min, Math.min(contrast.value.max, Number(Number(value).toFixed(2))))

  try {
    const response = await fetch('/api/contrast', {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ value: nextValue }),
    })

    if (!response.ok) {
      throw new Error(await getResponseError(response))
    }

    const result = await response.json()

    if (requestVersion === contrastControlVersion) {
      contrast.value = result
      previewStreamVersion.value += 1
    }
  } catch (exc) {
    if (requestVersion === contrastControlVersion) {
      contrastError.value = exc.message
    }
  } finally {
    if (requestVersion === contrastControlVersion) {
      contrastBusy.value = false
    }
  }
}

async function loadFiles() {
  filesBusy.value = true
  filesError.value = null

  try {
    const response = await fetch('/api/files')

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`)
    }

    const result = await response.json()
    files.value = result.files
    filesDirectory.value = result.directory
  } catch (exc) {
    filesError.value = exc.message
  } finally {
    filesBusy.value = false
  }
}

async function setWhiteBalanceAuto() {
  whiteBalanceBusy.value = true
  whiteBalanceError.value = null

  try {
    const response = await fetch('/api/whitebalance', {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ auto: true }),
    })

    if (!response.ok) {
      throw new Error(await getResponseError(response))
    }

    const result = await response.json()
    whiteBalance.value = {
      ...whiteBalance.value,
      ...result,
    }
  } catch (exc) {
    whiteBalanceError.value = exc.message
  } finally {
    whiteBalanceBusy.value = false
  }
}

async function setWhiteBalanceManual() {
  whiteBalanceBusy.value = true
  whiteBalanceError.value = null

  try {
    const response = await fetch('/api/whitebalance/single', {
      method: 'POST',
    })

    if (!response.ok) {
      throw new Error(await getResponseError(response))
    }

    whiteBalance.value = await response.json()
  } catch (exc) {
    whiteBalanceError.value = exc.message
  } finally {
    whiteBalanceBusy.value = false
  }
}

async function setWhiteBalanceGains(redGain, blueGain) {
  if (redGain == null || blueGain == null) {
    return
  }

  whiteBalanceBusy.value = true
  whiteBalanceError.value = null

  try {
    const response = await fetch('/api/whitebalance/gains', {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        red_gain: Number(Number(redGain).toFixed(2)),
        blue_gain: Number(Number(blueGain).toFixed(2)),
      }),
    })

    if (!response.ok) {
      throw new Error(await getResponseError(response))
    }

    whiteBalance.value = await response.json()
  } catch (exc) {
    whiteBalanceError.value = exc.message
  } finally {
    whiteBalanceBusy.value = false
  }
}

async function setWhiteBalanceFromSample() {
  whiteBalanceError.value = null

  const sample = rgbSample.value
  const currentRed = Number(whiteBalance.value?.red_gain)
  const currentBlue = Number(whiteBalance.value?.blue_gain)

  if (
    !sample
    || !Number.isFinite(currentRed)
    || !Number.isFinite(currentBlue)
    || !Number.isFinite(sample.red)
    || !Number.isFinite(sample.green)
    || !Number.isFinite(sample.blue)
    || sample.red <= 0
    || sample.green <= 0
    || sample.blue <= 0
  ) {
    whiteBalanceError.value = t('whiteBalance.noRgbSample')
    return
  }

  const nextRed = Math.max(0.01, Math.min(32, currentRed * sample.green / sample.red))
  const nextBlue = Math.max(0.01, Math.min(32, currentBlue * sample.green / sample.blue))

  await setWhiteBalanceGains(nextRed, nextBlue)
}

function setWhiteBalanceRedGain(value) {
  setWhiteBalanceGains(value, whiteBalance.value?.blue_gain)
}

function setWhiteBalanceBlueGain(value) {
  setWhiteBalanceGains(whiteBalance.value?.red_gain, value)
}

async function setFramerate(fps) {
  const result = await runCameraControl(async () => {
    const response = await fetch('/api/framerate', {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ fps }),
    })

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`)
    }

    return response.json()
  })

  framerate.value = result
}

async function setExposureMode(mode) {
  const auto = mode !== 'manual'
  const body = { auto, mode }

  if (!auto && exposure.value?.exposure_time_us) {
    body.exposure_time_us = exposure.value.exposure_time_us
  }
  if (!auto && exposure.value?.analogue_gain != null) {
    body.analogue_gain = exposure.value.analogue_gain
  }

  exposureError.value = null
  try {
    const result = await runCameraControl(async () => {
      const response = await fetch('/api/exposure', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })

      if (!response.ok) throw new Error(await getResponseError(response))
      return response.json()
    })

    const nextExposure = { ...exposure.value, ...result }
    if (result.exposure_time_us == null) {
      nextExposure.exposure_time_us = exposure.value?.exposure_time_us
    }
    if (result.analogue_gain == null) {
      nextExposure.analogue_gain = exposure.value?.analogue_gain
    }

    exposure.value = nextExposure
  } catch (exc) {
    exposureError.value = exc.message
  }
}

async function shutdownPi() {
  if (!window.confirm(t('confirm.shutdown'))) {
    return
  }

  shutdownBusy.value = true
  shutdownError.value = null
  stopCameraPolling()

  try {
    const response = await fetch('/api/system/shutdown', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        confirm: 'shutdown',
      }),
    })

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`)
    }

    shuttingDown.value = true
  } catch (exc) {
    shutdownError.value = exc.message
    startCameraPolling()
  } finally {
    shutdownBusy.value = false
  }
}

async function loadCameraPage() {
  error.value = null

  try {
    const response = await fetch('/api/status')

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`)
    }

    status.value = await response.json()

    if (status.value.camera.connected) {
      await loadExposure()
      await loadFramerate()
      await loadPreviewResolution()
      await loadWhiteBalance()
      await loadSaturation()
      await loadContrast()
      startCameraPolling()
    }
  } catch (exc) {
    error.value = exc.message
  }
}

async function handlePageChange() {
  // Abort old-page requests before creating the next page's stream.
  stopCameraPolling()
  currentPage.value = window.location.hash === '#files' ? 'files' : window.location.hash === '#liveview' ? 'liveview' : 'camera'
  previewStreamVersion.value += 1

  if (currentPage.value === 'liveview') {
    try {
      if (!status.value) await loadCameraPage()
      else await loadPreviewResolution()
    } catch (exc) {
      previewResolutionError.value = exc.message
    }
    return
  }

  if (currentPage.value === 'files') {
    await loadFiles()
    return
  }

  await loadCameraPage()
}

onMounted(async () => {
  window.addEventListener('hashchange', handlePageChange)
  startPingPolling()
  await handlePageChange()
})

onUnmounted(() => {
  window.removeEventListener('hashchange', handlePageChange)
  stopCameraPolling()
  stopPhotoStatusPolling()
  stopPingPolling()
})
</script>

<template>
  <section v-if="currentPage === 'liveview'" ref="liveviewPanel" id="liveview-panel" :aria-label="t('navigation.liveview')">
    <div class="liveview-image-area"
      @pointerdown="startLiveviewDrag" @pointermove="moveLiveviewDrag"
      @pointerup="endLiveviewDrag" @pointercancel="endLiveviewDrag" @lostpointercapture="endLiveviewDrag">
      <img v-if="status?.camera?.connected" ref="liveviewImage" :key="previewStreamVersion" class="liveview-image"
        :class="'liveview-' + liveviewMode"
        :style="{ transform: `translate(calc(-50% + ${liveviewOffset.x}px), calc(-50% + ${liveviewOffset.y}px)) scale(${previewFlip.includes('h') ? -1 : 1}, ${previewFlip.includes('v') ? -1 : 1})` }"
        :src="`/api/stream?view=${previewStreamVersion}`" :alt="t('aria.liveCameraImage')" draggable="false">
      <p v-else class="liveview-error">{{ status?.camera?.error || t('status.cameraNotConnected') }}</p>
      <LiveviewMeasurements v-if="status?.camera?.connected" v-model:mode="measurementMode"
        :image="liveviewImage" :size="previewResolution?.size ?? null"
        :fit="liveviewMode" :offset="liveviewOffset" :flip="previewFlip"
        :fov="parseFovValue()" :unit="fovUnit" @calibrate="applyFovCalibration" />
    </div>
    <div v-if="status?.camera?.connected" class="preview-flip-controls" role="group" :aria-label="t('preview.flip')">
      <button type="button" :class="{ 'active-choice': previewFlip.includes('h') }" :aria-pressed="previewFlip.includes('h')" :title="t('preview.flipHorizontal')" @click="togglePreviewFlip('h')">{{ t('preview.horizontal') }}</button>
      <button type="button" :class="{ 'active-choice': previewFlip.includes('v') }" :aria-pressed="previewFlip.includes('v')" :title="t('preview.flipVertical')" @click="togglePreviewFlip('v')">{{ t('preview.vertical') }}</button>
    </div>
    <div class="liveview-actions">
      <button :disabled="liveviewMode === 'width'" @click="setLiveviewMode('width')">{{ t('liveview.width') }}</button>
      <button :disabled="liveviewMode === 'height'" @click="setLiveviewMode('height')">{{ t('liveview.height') }}</button>
      <button @click="leaveLiveview">{{ t('liveview.back') }}</button>
      <span class="liveview-fullscreen-hint">{{ t('liveview.fullscreenHint') }}</span>
    </div>
    <span class="liveview-ping" :title="t('status.pingHint')">
      {{ t('status.ping') }}: {{ pingMs === null ? '—' : `${pingMs} ms` }}
    </span>
  </section>
  <main v-else-if="currentPage === 'camera'" id="camera-layout">
    <header id="topbar">
      <nav id="navigation-panel" :aria-label="t('aria.mainNavigation')">
        <button disabled>
          {{ t('navigation.camera') }}
        </button>
        <button @click="openLiveview">{{ t('navigation.liveview') }}</button>
        <button @click="showPage('files')">
          {{ t('navigation.files') }}
        </button>
        <button
          :disabled="shutdownBusy || shuttingDown"
          @click="shutdownPi"
        >
          {{ shutdownBusy ? t('navigation.stoppingPi') : t('navigation.stopPi') }}
        </button>
      </nav>

      <section id="system-status" aria-live="polite">
        <template v-if="shuttingDown">
          <span class="status-primary">{{ t('status.shuttingDown') }}</span>
          <span class="status-detail">{{ t('status.shutdownWait') }}</span>
        </template>
        <template v-else-if="shutdownError">
          <span class="status-primary">{{ t('status.shutdownError') }}</span>
          <span class="status-detail">{{ shutdownError }}</span>
        </template>
        <template v-else-if="error">
          <span class="status-primary">{{ t('status.cameraError') }}</span>
          <span class="status-detail">{{ error }}</span>
        </template>
        <template v-else-if="status">
          <span class="status-primary">MicroPiHQ: {{ status.status }}</span>
          <span class="status-detail">
            <template v-if="!status.camera.connected">
              {{ t('common.notConnected') }}
              <template v-if="status.camera.error"> · {{ status.camera.error }}</template>
            </template>
            <template v-else>
              {{ status.camera.model || t('common.unknownModel') }}
              · {{ status.camera.hostname || '—' }}
              · {{ status.camera.ip_address || '—' }}
            </template>
          </span>
        </template>
        <template v-else>
          <span class="status-primary">MicroPiHQ</span>
          <span class="status-detail">{{ t('common.loadingStatus') }}</span>
        </template>
        <span v-if="!shuttingDown" class="status-ping" :title="t('status.pingHint')">
          {{ t('status.ping') }}: {{ pingMs === null ? '—' : `${pingMs} ms` }}
        </span>
      </section>

      <div class="topbar-actions">
        <div class="language-switch" role="group" :aria-label="t('aria.language')">
          <button type="button" :disabled="language === 'nl'" @click="setLanguage('nl')">NL</button>
          <button type="button" :disabled="language === 'en'" @click="setLanguage('en')">EN</button>
        </div>

        <a href="https://henkrijneveld.nl" target="_blank">
          <img
            class="app-logo"
            :src="mannetjeUrl"
            alt="MicroPiHQ"
          >
        </a>
      </div>
    </header>

    <section id="preview-panel" :aria-label="t('aria.livePreview')">
      <img
        v-if="status?.camera?.connected"
        ref="previewImage"
        :key="previewStreamVersion"
        :style="{ '--preview-flip-x': previewFlip.includes('h') ? -1 : 1, '--preview-flip-y': previewFlip.includes('v') ? -1 : 1 }"
        :src="`/api/stream?view=${previewStreamVersion}`"
        :alt="t('aria.liveCameraImage')"
      >
      <p v-else-if="status && !status.camera.connected">
        {{ t('status.cameraNotConnected') }}<template v-if="status.camera.error"> · {{ status.camera.error }}</template>
      </p>
      <div v-if="status?.camera?.connected" class="preview-display-controls">
        <div class="preview-flip-controls" role="group" :aria-label="t('preview.flip')">
          <button type="button" :aria-pressed="previewFlip.includes('h')" :title="t('preview.flipHorizontal')" @click="togglePreviewFlip('h')">{{ t('preview.horizontal') }}</button>
          <button type="button" :aria-pressed="previewFlip.includes('v')" :title="t('preview.flipVertical')" @click="togglePreviewFlip('v')">{{ t('preview.vertical') }}</button>
        </div>
      </div>
    </section>

    <aside id="controls-panel" :aria-label="t('aria.cameraSettings')">
      <section v-if="framerate" id="frame-rate-panel" class="ui-panel">
        <div class="frame-rate-groups">
          <div class="frame-rate-group">
            <h2>{{ t('frameRate.title') }}</h2>
            <div class="button-row">
              <button
                v-for="fps in framerate.options"
                :key="fps"
                :disabled="cameraControlBusy || photoBusy || framerate.fps === fps"
                @click="setFramerate(fps)"
              >
                {{ fps }} fps
              </button>
            </div>
          </div>
          <div v-if="previewResolution" class="frame-rate-group">
            <h2>{{ t('preview.resolution') }}</h2>
            <div class="button-row">
              <button
                v-for="option in previewResolution.options"
                :key="option"
                :disabled="cameraControlBusy || photoBusy || shuttingDown || previewResolution.resolution === option"
                :aria-pressed="previewResolution.resolution === option"
                @click="setPreviewResolution(option)"
              >
                {{ t('preview.' + option) }}
              </button>
            </div>
          </div>
        </div>
        <p v-if="previewResolutionError" class="error-message compact-info">{{ previewResolutionError }}</p>
      </section>

      <section v-if="exposure" id="exposure-panel" class="ui-panel">
        <h2>{{ t('exposure.title') }}</h2>
        <div class="button-row">
          <button
            :disabled="cameraControlBusy || photoBusy || exposure.mode === 'auto'"
            @click="setExposureMode('auto')"
          >
            {{ t('common.auto') }}
          </button>
          <button
            :disabled="cameraControlBusy || photoBusy || exposure.mode === 'auto_1x'"
            @click="setExposureMode('auto_1x')"
          >
            {{ t('exposure.autoFixedGain', { gain: exposure.fixed_analogue_gain ?? 2 }) }}
          </button>
          <button
            :disabled="cameraControlBusy || photoBusy || exposure.mode === 'manual'"
            @click="setExposureMode('manual')"
          >
            {{ t('common.manual') }}
          </button>
        </div>

        <NumberStepper
          :model-value="exposure.exposure_value ?? 0"
          :step="0.25"
          :inner-step="0.25"
          :outer-step="exposure.aeb_stops ?? 1"
          :min="exposure.exposure_value_min ?? -2"
          :max="exposure.exposure_value_max ?? 2"
          suffix="EV"
          :disabled="cameraControlBusy || photoBusy || !exposure.auto"
          @commit="setExposureValue"
        />

        <NumberStepper
          :model-value="exposure.exposure_time_us == null ? 0 : exposure.exposure_time_us / 1000"
          :step="1"
          :min="0.001"
          suffix="ms"
          :disabled="cameraControlBusy || photoBusy || exposure.auto"
          @commit="setManualExposureTime"
        />

        <NumberStepper
          :model-value="exposure.analogue_gain ?? exposure.analogue_gain_min ?? 1"
          :step="0.1"
          :inner-step="0.1"
          :outer-step="1"
          :min="exposure.analogue_gain_min ?? 1"
          :max="exposure.analogue_gain_max ?? 16"
          suffix="×"
          :disabled="cameraControlBusy || photoBusy || exposure.auto"
          @commit="setManualAnalogueGain"
        />

        <p class="compact-info">
          {{ t('exposure.shutterSpeed') }}: {{ formatExposureTime(exposure.exposure_time_us) }} · {{ t('exposure.analogue') }} {{ formatAnalogueGain(exposure.analogue_gain) }} · {{ t('exposure.digital') }} {{ formatDigitalGain(exposure.digital_gain) }}
        </p>
        <p v-if="exposureError" class="error-message">{{ exposureError }}</p>
      </section>

      <section v-if="whiteBalance" id="white-balance-panel" class="ui-panel">
        <h2>{{ t('whiteBalance.title') }}</h2>
        <div class="button-row">
          <button
            :disabled="whiteBalanceBusy || photoBusy || whiteBalance.auto"
            @click="setWhiteBalanceAuto"
          >
            {{ t('common.auto') }}
          </button>
          <button
            :disabled="whiteBalanceBusy || photoBusy"
            @click="setWhiteBalanceManual"
          >
            {{ whiteBalanceBusy ? t('whiteBalance.measuring') : t('common.manual') }}
          </button>
          <button
            :disabled="whiteBalanceBusy || photoBusy || !rgbSample"
            @click="setWhiteBalanceFromSample"
          >
            SetWB
          </button>
        </div>
        <p class="compact-info">
          {{ whiteBalance.auto ? t('common.auto') : t('common.manual') }} · {{ t('whiteBalance.red') }} {{ formatColourGain(whiteBalance.red_gain) }} · {{ t('whiteBalance.blue') }} {{ formatColourGain(whiteBalance.blue_gain) }} ·
          {{ whiteBalance.colour_temperature == null ? '—' : `${whiteBalance.colour_temperature} K` }}
        </p>
        <p v-if="whiteBalanceError" class="error-message compact-info">
          {{ t('common.error') }}: {{ whiteBalanceError }}
        </p>
        <RgbHistogram
          :source-element="previewImage"
          :interval-ms="500"
          :paused="photoBusy || whiteBalanceBusy || contrastBusy || saturationBusy || cameraControlBusy"
          @sample="updateRgbSample"
        />
        <div class="white-balance-adjustments">
          <div class="white-balance-adjustment">
            <span>{{ t('whiteBalance.red') }}</span>
            <NumberStepper
              :model-value="whiteBalance.red_gain ?? 1"
              :step="0.01"
              :min="0.01"
              :max="32"
              :disabled="whiteBalanceBusy || photoBusy || whiteBalance.auto"
              @commit="setWhiteBalanceRedGain"
            />
          </div>
          <div class="white-balance-adjustment">
            <span>{{ t('whiteBalance.blue') }}</span>
            <NumberStepper
              :model-value="whiteBalance.blue_gain ?? 1"
              :step="0.01"
              :min="0.01"
              :max="32"
              :disabled="whiteBalanceBusy || photoBusy || whiteBalance.auto"
              @commit="setWhiteBalanceBlueGain"
            />
          </div>
        </div>
      </section>

      <section v-if="saturation" id="saturation-panel" class="ui-panel">
        <h2>{{ t('saturation.title') }}</h2>
        <NumberStepper
          :model-value="saturation.value"
          :step="0.01"
          :min="saturation.min"
          :max="saturation.max"
          suffix="×"
          :disabled="photoBusy || saturationBusy || shuttingDown"
          @commit="setSaturation"
        />
        <p class="compact-info">
          {{ t('saturation.range') }}: {{ formatSaturation(saturation.min) }}×–{{ formatSaturation(saturation.max) }}×
          <span v-if="saturationBusy"> · {{ t('saturation.setting') }}</span>
        </p>
        <p v-if="saturationError" class="error-message compact-info">
          {{ t('common.error') }}: {{ saturationError }}
        </p>
      </section>

      <section v-if="contrast" id="contrast-panel" class="ui-panel">
        <h2>{{ t('contrast.title') }}</h2>
        <NumberStepper
          :model-value="contrast.value"
          :step="0.01"
          :outer-step="0.05"
          :min="contrast.min"
          :max="contrast.max"
          suffix="×"
          :disabled="photoBusy || contrastBusy || saturationBusy || cameraControlBusy || whiteBalanceBusy || shuttingDown"
          @commit="setContrast"
        />
        <p class="compact-info">
          {{ t('contrast.range') }}: {{ formatSaturation(contrast.min) }}×–{{ formatSaturation(contrast.max) }}×
          <span v-if="contrastBusy"> · {{ t('contrast.setting') }}</span>
        </p>
        <p v-if="contrastError" class="error-message compact-info">
          {{ t('common.error') }}: {{ contrastError }}
        </p>
      </section>
    </aside>

    <section id="capture-panel" class="ui-panel" :aria-label="t('aria.capturePhoto')">
      <label class="photo-name">
        <span>{{ t('capture.photoName') }}</span>
        <input
          v-model="photoName"
          :disabled="photoBusy"
          type="text"
        >
      </label>

      <div class="capture-mode">
        <span>{{ t('capture.mode') }}</span>
        <button
          :disabled="photoBusy || captureMode === 'single'"
          @click="captureMode = 'single'"
        >
          {{ t('capture.single') }}
        </button>
        <button
          :disabled="photoBusy || captureMode === 'hdr3'"
          @click="captureMode = 'hdr3'"
        >
          HDR-3
        </button>
        <button
          :disabled="photoBusy || captureMode === 'hdr5'"
          @click="captureMode = 'hdr5'"
        >
          HDR-5
        </button>
      </div>

      <div class="capture-action">
        <button
          :disabled="photoBusy || !photoName.trim()"
          @click="takePhoto"
        >
          {{ photoBusy ? (isHdrMode() ? t('capture.takingMode', { mode: captureModeLabel() }) : t('capture.taking')) : t('capture.takePhoto') }}
        </button>
      </div>

      <div class="fov-setting">
        <span>FOV</span>
        <input
          v-model="fovValue"
          :disabled="photoBusy"
          type="text"
          inputmode="decimal"
          :placeholder="t('capture.fovPlaceholder')"
          :aria-label="t('aria.fov')"
        >
        <button
          :disabled="photoBusy || fovUnit === 'µm'"
          type="button"
          @click="fovUnit = 'µm'"
        >
          µm
        </button>
        <button
          :disabled="photoBusy || fovUnit === 'mm'"
          type="button"
          @click="fovUnit = 'mm'"
        >
          mm
        </button>
        <button
          :disabled="photoBusy || fovUnit === 'cm'"
          type="button"
          @click="fovUnit = 'cm'"
        >
          cm
        </button>
      </div>

      <div
        id="capture-feedback"
        aria-live="polite"
        :style="{ gridTemplateColumns: photoBusy && isHdrMode() ? '82px minmax(0, 1fr)' : 'minmax(0, 1fr)' }"
      >
        <div
          v-show="photoBusy && isHdrMode()"
          class="capture-progress"
          :class="{ visible: photoBusy && isHdrMode() }"
          :style="{ gridTemplateColumns: `repeat(${photoProgress?.total || (captureMode === 'hdr5' ? 5 : 3)}, 1fr)` }"
          aria-hidden="true"
        >
          <span
            v-for="step in (photoProgress?.total || (captureMode === 'hdr5' ? 5 : 3))"
            :key="step"
            class="capture-progress-block"
            :class="{ complete: photoProgress?.aeb && photoProgress.step >= step }"
          ></span>
        </div>

        <span
          v-if="photoError"
          id="capture-status-text"
          class="error-message"
        >
          {{ t('common.error') }}: {{ photoError }}
        </span>
        <span
          v-else-if="photoBusy && photoProgress?.aeb"
          id="capture-status-text"
        >
          {{ t('capture.captureMode', { mode: captureModeLabel(photoProgress.mode) }) }}
          <template v-if="photoProgress.step > 0">
            {{ photoProgress.step }}/{{ photoProgress.total }} · {{ formatAebEv(photoProgress.ev) }}
          </template>
        </span>
        <span
          v-else-if="photoBusy"
          id="capture-status-text"
        >
          {{ t('capture.making') }}
        </span>
        <span
          v-else-if="lastSavedFiles.length > 0"
          id="capture-status-text"
          :title="lastSavedFiles.join(' · ')"
        >
          <strong>{{ t('capture.saved') }}</strong> {{ lastSavedFiles.join(' · ') }}
        </span>
        <span
          v-else
          id="capture-status-text"
        >
          <strong>{{ t('capture.ready') }}</strong>
        </span>
      </div>
    </section>
  </main>

  <main v-else id="files-layout">
    <nav :aria-label="t('aria.mainNavigation')">
      <button @click="showPage('camera')">
        Camera
      </button>
      <button @click="openLiveview">{{ t('navigation.liveview') }}</button>
      <button disabled>
        {{ t('navigation.files') }}
      </button>
      <button
        :disabled="shutdownBusy || shuttingDown"
        @click="shutdownPi"
      >
        {{ shutdownBusy ? t('navigation.stoppingPi') : t('navigation.stopPi') }}
      </button>
    </nav>

    <section id="files-system-status" aria-live="polite">
      <span class="files-status-text">MicroPiHQ</span>
      <span class="status-ping" :title="t('status.pingHint')">
        {{ t('status.ping') }}: {{ pingMs === null ? '—' : `${pingMs} ms` }}
      </span>
    </section>

    <div class="topbar-actions">
      <div class="language-switch" role="group" :aria-label="t('aria.language')">
        <button type="button" :disabled="language === 'nl'" @click="setLanguage('nl')">NL</button>
        <button type="button" :disabled="language === 'en'" @click="setLanguage('en')">EN</button>
      </div>

      <img
        class="app-logo"
        :src="mannetjeUrl"
        alt="MicroPiHQ"
      >
    </div>

    <section class="ui-panel">
      <h2>{{ t('files.title') }}</h2>
      <button
        :disabled="filesBusy"
        @click="loadFiles"
      >
        {{ filesBusy ? t('common.refreshing') : t('common.refresh') }}
      </button>

      <p v-if="filesDirectory">{{ t('files.folder') }} {{ filesDirectory }}</p>
      <p v-if="filesError">{{ t('files.error') }} {{ filesError }}</p>
      <p v-else-if="!filesBusy && files.length === 0">{{ t('files.none') }}</p>

      <table v-else-if="files.length > 0">
        <thead>
          <tr>
            <th>{{ t('files.file') }}</th>
            <th>{{ t('files.size') }}</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="file in files"
            :key="file.name"
          >
            <td>{{ file.name }}</td>
            <td>{{ formatFileSize(file.size_bytes) }}</td>
            <td>
              <a
                :href="fileOpenUrl(file.name)"
                target="_blank"
                rel="noopener noreferrer"
              >
                {{ t('common.open') }}
              </a>
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  </main>
</template>
