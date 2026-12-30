// The little the game needs from Android that Blood's ui host does not offer:
// reading the sprite pack from the APK, a save file, and sound effects (synthesized, no audio files).
#include <aaudio/AAudio.h>
#include <android/asset_manager.h>
#include <android/native_activity.h>
#include <math.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define EXPORT __attribute__((visibility("default")))

static AAssetManager *g_assets;
static char g_save[512];
static char g_tmp[520];

EXPORT void zombie_native_init(uint64_t activity) {
    ANativeActivity *a = (ANativeActivity *)(uintptr_t)activity;
    g_assets = a->assetManager;
    snprintf(g_save, sizeof(g_save), "%s/save.json", a->internalDataPath);
    snprintf(g_tmp, sizeof(g_tmp), "%s.tmp", g_save);
}

EXPORT uint64_t zombie_asset_size(void) {
    AAsset *f = g_assets ? AAssetManager_open(g_assets, "game.pak", AASSET_MODE_STREAMING) : NULL;
    if (!f) return 0;
    uint64_t size = (uint64_t)AAsset_getLength64(f);
    AAsset_close(f);
    return size;
}

EXPORT uint64_t zombie_asset_read(uint8_t *out, uint64_t len) {
    AAsset *f = g_assets ? AAssetManager_open(g_assets, "game.pak", AASSET_MODE_STREAMING) : NULL;
    if (!f) return 0;
    uint64_t done = 0;
    while (done < len) {
        int n = AAsset_read(f, out + done, (size_t)(len - done));
        if (n <= 0) break;
        done += (uint64_t)n;
    }
    AAsset_close(f);
    return done;
}

EXPORT uint64_t zombie_save_read(uint8_t *out, uint64_t len) {
    FILE *f = fopen(g_save, "rb");
    if (!f) return 0;
    uint64_t n = fread(out, 1, (size_t)len, f);
    fclose(f);
    return n;
}

// Written to a temporary file first so a killed app never leaves half a save.
EXPORT void zombie_save_write(const uint8_t *data, uint64_t len) {
    FILE *f = fopen(g_tmp, "wb");
    if (!f) return;
    int ok = fwrite(data, 1, (size_t)len, f) == len;
    ok = fclose(f) == 0 && ok;
    if (ok) rename(g_tmp, g_save);
}

// ------------------------------------------------------------------ sound

#define RATE 24000
#define VOICES 12

typedef struct { int id; uint32_t t; uint32_t noise; float low; } Voice;

static Voice g_voices[VOICES];           // audio thread only
static atomic_uint g_queue[16];          // id + 1, game thread -> audio thread
static atomic_uint g_head;
static unsigned g_tail;                  // audio thread only
static unsigned g_quiet;                 // audio thread only
static AAudioStream *g_stream;           // game thread only
static atomic_bool g_broken;

// seconds, noise amount, tone start Hz, tone end Hz, tone amount, low-pass, volume
static const float SOUNDS[14][7] = {
    {0.10f, 0.8f, 320, 90, 0.5f, 0.55f, 0.35f},  // pistol
    {0.28f, 1.0f, 140, 50, 0.6f, 0.30f, 0.55f},  // shotgun
    {0.07f, 0.9f, 260, 100, 0.4f, 0.65f, 0.25f}, // rifle
    {0.35f, 0.7f, 90, 260, 0.3f, 0.12f, 0.45f},  // rocket
    {0.60f, 1.0f, 80, 30, 0.8f, 0.10f, 0.75f},   // explosion
    {0.09f, 0.6f, 180, 60, 0.6f, 0.15f, 0.30f},  // splat
    {0.16f, 0.4f, 120, 60, 1.0f, 0.20f, 0.45f},  // barricade hit
    {0.18f, 0.0f, 660, 1320, 0.7f, 1.0f, 0.25f}, // purchase
    {0.12f, 0.3f, 900, 500, 0.4f, 0.90f, 0.15f}, // reload
    {0.90f, 0.5f, 110, 55, 0.9f, 0.08f, 0.60f},  // boss roar
    {1.40f, 1.0f, 60, 28, 0.5f, 0.05f, 0.85f},   // thunder
    {0.14f, 0.7f, 1500, 200, 0.6f, 0.85f, 0.28f},// lightning gun
    {0.22f, 1.0f, 90, 80, 0.1f, 0.14f, 0.35f},   // flame
    {0.12f, 0.3f, 520, 140, 0.8f, 0.50f, 0.35f}, // crossbow
};

static float voice_sample(Voice *v) {
    const float *s = SOUNDS[v->id];
    float len = s[0] * RATE;
    float p = (float)v->t / len;
    if (p >= 1.0f) { v->id = -1; return 0.0f; }
    v->noise = v->noise * 1664525u + 1013904223u;
    float white = (float)(v->noise >> 16) / 32768.0f - 1.0f;
    v->low += s[5] * (white - v->low);
    float t = (float)v->t / RATE;
    float freq = s[2] + (s[3] - s[2]) * p * 0.5f;
    float tone = sinf(6.2831853f * freq * t);
    float env = (1.0f - p) * (1.0f - p);
    v->t++;
    return (v->low * s[1] + tone * s[4]) * env * s[6];
}

static aaudio_data_callback_result_t audio_cb(AAudioStream *stream, void *user, void *data, int32_t frames) {
    (void)stream; (void)user;
    float *out = data;
    unsigned head = atomic_load_explicit(&g_head, memory_order_acquire);
    if (head - g_tail > 16) g_tail = head - 16;
    while (g_tail != head) {
        unsigned q = atomic_load_explicit(&g_queue[g_tail % 16], memory_order_relaxed);
        g_tail++;
        if (!q) continue;
        int slot = 0;
        for (int i = 0; i < VOICES; i++) {
            if (g_voices[i].id < 0) { slot = i; break; }
            if (g_voices[i].t > g_voices[slot].t) slot = i;
        }
        g_voices[slot] = (Voice){(int)q - 1, 0, g_tail * 7919u + 1u, 0.0f};
    }
    int active = 0;
    for (int32_t i = 0; i < frames; i++) {
        float mix = 0.0f;
        for (int k = 0; k < VOICES; k++) {
            if (g_voices[k].id >= 0) { mix += voice_sample(&g_voices[k]); active = 1; }
        }
        out[i] = mix > 1.0f ? 1.0f : mix < -1.0f ? -1.0f : mix;
    }
    g_quiet = active ? 0 : g_quiet + (unsigned)frames;
    // Let the device sleep after two seconds of silence; the next effect restarts the stream.
    return g_quiet > 2 * RATE ? AAUDIO_CALLBACK_RESULT_STOP : AAUDIO_CALLBACK_RESULT_CONTINUE;
}

static void audio_error(AAudioStream *stream, void *user, aaudio_result_t error) {
    (void)stream; (void)user; (void)error;
    atomic_store(&g_broken, 1);
}

static void audio_open(void) {
    AAudioStreamBuilder *b = NULL;
    if (AAudio_createStreamBuilder(&b) != AAUDIO_OK) return;
    AAudioStreamBuilder_setFormat(b, AAUDIO_FORMAT_PCM_FLOAT);
    AAudioStreamBuilder_setChannelCount(b, 1);
    AAudioStreamBuilder_setSampleRate(b, RATE);
    AAudioStreamBuilder_setPerformanceMode(b, AAUDIO_PERFORMANCE_MODE_LOW_LATENCY);
    AAudioStreamBuilder_setDataCallback(b, audio_cb, NULL);
    AAudioStreamBuilder_setErrorCallback(b, audio_error, NULL);
    for (int i = 0; i < VOICES; i++) g_voices[i].id = -1;
    if (AAudioStreamBuilder_openStream(b, &g_stream) != AAUDIO_OK) g_stream = NULL;
    AAudioStreamBuilder_delete(b);
}

EXPORT void zombie_sfx(uint64_t id) {
    if (id >= 14) return;
    if (g_stream && atomic_exchange(&g_broken, 0)) {
        AAudioStream_close(g_stream);
        g_stream = NULL;
    }
    if (!g_stream) audio_open();
    if (!g_stream) return;
    unsigned head = atomic_load_explicit(&g_head, memory_order_relaxed);
    atomic_store_explicit(&g_queue[head % 16], (unsigned)id + 1u, memory_order_relaxed);
    atomic_store_explicit(&g_head, head + 1u, memory_order_release);
    aaudio_stream_state_t state = AAudioStream_getState(g_stream);
    if (state == AAUDIO_STREAM_STATE_STARTED || state == AAUDIO_STREAM_STATE_STARTING) return;
    if (state == AAUDIO_STREAM_STATE_STOPPING) return;
    if (state != AAUDIO_STREAM_STATE_OPEN && state != AAUDIO_STREAM_STATE_STOPPED) AAudioStream_requestStop(g_stream);
    g_quiet = 0;
    AAudioStream_requestStart(g_stream);
}
