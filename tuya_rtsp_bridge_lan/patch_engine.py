"""Patch pkg/rtsp/bridge.go of tuya-ipc-terminal (bridge commit 226b082).

Start() waits without limit for a camera that never answers, while holding the bridge
lock. After 5 minutes the cleanup routine blocks on that lock while holding the server
lock, and from then on every RTSP client hangs, for all cameras.
- give up after a timeout
- release peer connection and MQTT client when the start fails
Fails the build if the source does not match what this patch expects."""
import sys

path = sys.argv[1]
src = open(path, encoding="utf-8", newline="").read().replace("\r\n", "\n")


def replace_once(old, new):
    global src
    n = src.count(old)
    if n != 1:
        sys.exit(f"patch_engine: expected 1 match, found {n}: {old[:60]!r}")
    src = src.replace(old, new)


replace_once(
    """func (wb *WebRTCBridge) Start() error {
	wb.mutex.Lock()
	defer wb.mutex.Unlock()

	if wb.connected {
		return errors.New("bridge already connected")
	}
""",
    """// startTimeout limits how long a camera may take to answer (patch).
const startTimeout = 25 * time.Second

func waitTimeout(w *utils.Waiter, what string) error {
	timer := time.AfterFunc(startTimeout, func() {
		w.Done(fmt.Errorf("%s: no answer within %v", what, startTimeout))
	})
	defer timer.Stop()
	return w.Wait()
}

// releaseFailedStart frees what a failed Start() leaves behind (patch).
func (wb *WebRTCBridge) releaseFailedStart() {
	wb.cancel()
	camera, peer, mqttClient := wb.cameraClient, wb.peerConnection, wb.mqttClient
	go func() {
		if camera != nil {
			camera.SendDisconnect()
		}
		if peer != nil {
			peer.Close()
		}
		if mqttClient != nil {
			mqttClient.Stop()
		}
	}()
}

func (wb *WebRTCBridge) Start() (err error) {
	wb.mutex.Lock()
	defer wb.mutex.Unlock()

	if wb.connected {
		return errors.New("bridge already connected")
	}

	defer func() {
		if err != nil {
			wb.releaseFailedStart()
		}
	}()
""",
)
replace_once("wb.mqttClient.Connected.Wait()", 'waitTimeout(&wb.mqttClient.Connected, "mqtt")')
replace_once("wb.waiter.Wait()", 'waitTimeout(&wb.waiter, "camera")')

open(path, "w", encoding="utf-8", newline="\n").write(src)
print("patch_engine: bridge.go patched")
