import { useEffect, useState } from 'react'

// Long texts are read in sentence-sized chunks: some browsers cut off a single long utterance.
const MAX_CHUNK_LENGTH = 220

let activeCancel: (() => void) | null = null

export function ttsSupported(): boolean {
  return typeof window !== 'undefined' && 'speechSynthesis' in window
}

export function getCzechVoices(): SpeechSynthesisVoice[] {
  if (!ttsSupported()) return []
  return window.speechSynthesis
    .getVoices()
    .filter((voice) => voice.lang.toLowerCase().replace('_', '-').startsWith('cs'))
}

export function defaultCzechVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | undefined {
  return voices.find((voice) => voice.default) ?? voices[0]
}

export function resolveCzechVoice(
  voices: SpeechSynthesisVoice[],
  voiceURI?: string,
): SpeechSynthesisVoice | undefined {
  if (voiceURI) {
    const saved = voices.find((voice) => voice.voiceURI === voiceURI)
    if (saved) return saved
  }
  return defaultCzechVoice(voices)
}

export function stopSpeaking(): void {
  if (!ttsSupported()) return
  const synth = window.speechSynthesis
  const cancel = activeCancel
  activeCancel = null
  synth.cancel()
  if (synth.paused) synth.resume()
  cancel?.()
}

function splitForSpeech(text: string): string[] {
  const normalized = text.replace(/\s+/g, ' ').trim()
  if (normalized.length <= MAX_CHUNK_LENGTH) return [normalized]

  const rawPieces = normalized.match(/[^.!?…]+[.!?…]+[»"”']?|[^.!?…]+$/g) ?? [normalized]
  const pieces: string[] = []
  for (const raw of rawPieces) {
    const piece = raw.trim()
    if (!piece) continue
    if (piece.length <= MAX_CHUNK_LENGTH) {
      pieces.push(piece)
      continue
    }
    // A very long sentence without punctuation: split it into word-sized chunks.
    let current = ''
    for (const word of piece.split(' ')) {
      if (current && current.length + 1 + word.length > MAX_CHUNK_LENGTH) {
        pieces.push(current)
        current = word
      } else {
        current = current ? `${current} ${word}` : word
      }
    }
    if (current) pieces.push(current)
  }

  const chunks: string[] = []
  let current = ''
  for (const piece of pieces) {
    if (current && current.length + 1 + piece.length > MAX_CHUNK_LENGTH) {
      chunks.push(current)
      current = piece
    } else {
      current = current ? `${current} ${piece}` : piece
    }
  }
  if (current) chunks.push(current)
  return chunks.length > 0 ? chunks : [normalized]
}

/**
 * Read Czech text aloud. Any previous speech is stopped first.
 * `onEnd` fires when this speech ends, fails, is stopped or is replaced by another one.
 */
export function speakCzech(text: string, voiceURI?: string, onEnd?: () => void): boolean {
  if (!ttsSupported() || !text.trim()) return false
  const synth = window.speechSynthesis
  // Chrome/Edge sometimes swallow an utterance queued in the same tick as cancel().
  const wasBusy = synth.speaking || synth.pending
  stopSpeaking()

  const voice = resolveCzechVoice(getCzechVoices(), voiceURI)
  const chunks = splitForSpeech(text)
  let index = 0
  let finished = false

  const finish = () => {
    if (finished) return
    finished = true
    if (activeCancel === cancel) activeCancel = null
    onEnd?.()
  }
  const cancel = () => {
    finished = true
    onEnd?.()
  }
  activeCancel = cancel

  const speakNext = () => {
    if (finished) return
    const utterance = new SpeechSynthesisUtterance(chunks[index])
    utterance.lang = 'cs-CZ'
    utterance.rate = 0.9
    if (voice) utterance.voice = voice
    if (index === chunks.length - 1) {
      utterance.onend = finish
      utterance.onerror = finish
    } else {
      utterance.onend = () => {
        index += 1
        speakNext()
      }
      utterance.onerror = finish
    }
    synth.speak(utterance)
  }

  const start = () => {
    if (!finished) speakNext()
  }
  if (wasBusy) {
    window.setTimeout(start, 60)
  } else {
    start()
  }
  return true
}

export function useCzechVoices() {
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>(() => getCzechVoices())
  const [ready, setReady] = useState(false)

  useEffect(() => {
    if (!ttsSupported()) {
      setReady(true)
      return
    }
    const synth = window.speechSynthesis
    const update = () => setVoices(getCzechVoices())
    update()
    synth.addEventListener('voiceschanged', update)
    // Some browsers populate the voice list late and do not always fire the event.
    const timer = window.setTimeout(() => {
      update()
      setReady(true)
    }, 900)
    return () => {
      synth.removeEventListener('voiceschanged', update)
      window.clearTimeout(timer)
    }
  }, [])

  return { voices, ready }
}
