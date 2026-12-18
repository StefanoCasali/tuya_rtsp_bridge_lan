"""Patch the tuya-ipc-terminal engine vendored in tuya-rtsp-bridge (commit 226b082).

Usage: patch_engine.py <engine dir>   (vendor/tuya-ipc-terminal)

pkg/rtsp/bridge.go
  Start() waits without limit for a camera that never answers, while holding the bridge
  lock. After 5 minutes the cleanup routine blocks on that lock while holding the server
  lock, and from then on every RTSP client hangs, for all cameras.
  - give up after a timeout
  - release peer connection, MQTT client and camera session when the start fails
  Start() only finished for HD streams: for SD H.264 it never returned, even with the
  video flowing, so with the timeout every SD stream was torn down after 25 s.
  - an H.264 stream has started when its WebRTC connection is up, SD as well as HD

pkg/tuya/mqtt.go (and the MQTT setup in bridge.go)
  Every stream fetched new MQTT credentials and opened its own MQTT connection. Tuya keeps
  one such connection per account: each new one drops the previous, whose auto-reconnect
  then drops the new one. With several cameras (or SD + HD) the offers and candidates were
  lost ("mqtt client is closed", "no answer", "camera client disconnected").
  - one MQTT connection per account, shared by all streams and reference counted; new
    credentials are fetched only when there is no working connection
  - a connection that is replaced is disconnected, so it does not fight the new one
  - the camera session map is locked (it is now used by several streams at once)
  - after a reconnect the client is usable again (closed stayed true for ever)

pkg/rtsp/server.go
  A stream whose WebRTC connection failed or dropped kept its RTSP clients connected
  without sending anything, until the client's own timeout.
  - close the RTSP clients of a stream that failed to start or lost its connection,
    so they reconnect at once and get a fresh stream
  - removing a stopped stream from the map no longer removes a newer one with the same id

Fails the build if the source does not match what this patch expects."""
import os
import sys

root = sys.argv[1]
src = ""
name = ""


def load(rel):
    global src, name
    name = rel
    src = open(os.path.join(root, rel), encoding="utf-8", newline="").read().replace("\r\n", "\n")


def save():
    open(os.path.join(root, name), "w", encoding="utf-8", newline="\n").write(src)
    print(f"patch_engine: {name} patched")


def replace_once(old, new):
    global src
    n = src.count(old)
    if n != 1:
        sys.exit(f"patch_engine: {name}: expected 1 match, found {n}: {old[:60]!r}")
    src = src.replace(old, new)


# --- pkg/rtsp/bridge.go ------------------------------------------------------------
load("pkg/rtsp/bridge.go")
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
			if mqttClient != nil {
				mqttClient.RemoveCameraClient(camera.SessionId)
			}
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
replace_once(
    """	// Get app info
	appInfo, err := tuya.GetAppInfo(httpClient, wb.user.SessionData.ServerHost)
	if err != nil {
		return fmt.Errorf("failed to get app info: %v", err)
	}

	// Get MQTT config
	mqttConfig, err := tuya.GetMQTTConfig(httpClient, wb.user.SessionData.ServerHost)
	if err != nil {
		return fmt.Errorf("failed to get MQTT config: %v", err)
	}

	// Connect to MQTT broker
	wb.mqttClient, err = tuya.NewMqttClient(
		appInfo.Result.ClientId,
		wb.user.SessionData.LoginResult.Domain.MobileMqttsUrl,
		&mqttConfig.Result,
	)
""",
    """	// One MQTT connection per account, shared by every stream (patch): new credentials
	// and a new connection would make the broker drop the connection of the others.
	wb.mqttClient, err = tuya.SharedMqttClient(wb.user.UserKey, func() (*tuya.MQTTClient, error) {
		appInfo, err := tuya.GetAppInfo(httpClient, wb.user.SessionData.ServerHost)
		if err != nil {
			return nil, fmt.Errorf("failed to get app info: %v", err)
		}
		mqttConfig, err := tuya.GetMQTTConfig(httpClient, wb.user.SessionData.ServerHost)
		if err != nil {
			return nil, fmt.Errorf("failed to get MQTT config: %v", err)
		}
		return tuya.NewMqttClient(
			appInfo.Result.ClientId,
			wb.user.SessionData.LoginResult.Domain.MobileMqttsUrl,
			&mqttConfig.Result,
		)
	})
""",
)
replace_once(
    """			if !wb.isHEVC && wb.resolution == "hd" {
				_ = wb.cameraClient.SendResolution(0)
				wb.waiter.Done(nil)
			}
""",
    """			if !wb.isHEVC {
				if wb.resolution == "hd" {
					_ = wb.cameraClient.SendResolution(0)
				}
				// SD too, or Start() never returns (patch)
				wb.waiter.Done(nil)
			}
""",
)
replace_once("wb.mqttClient.Connected.Wait()", 'waitTimeout(&wb.mqttClient.Connected, "mqtt")')
replace_once("wb.waiter.Wait()", 'waitTimeout(&wb.waiter, "camera")')
# the MQTT connection is shared now: forget this camera session before releasing it
replace_once(
    """	// Stop MQTT client
	if wb.mqttClient != nil {
		wb.mqttClient.Stop()
	}
""",
    """	// Stop MQTT client
	if wb.mqttClient != nil {
		if wb.cameraClient != nil {
			wb.mqttClient.RemoveCameraClient(wb.cameraClient.SessionId)
		}
		wb.mqttClient.Stop()
	}
""",
)
save()

# --- pkg/tuya/mqtt.go --------------------------------------------------------------
load("pkg/tuya/mqtt.go")
replace_once('\t"fmt"\n\t"time"\n', '\t"fmt"\n\t"sync"\n\t"time"\n')
replace_once(
    """	cameras        map[string]*MQTTCameraClient // sessionId -> camera
	closed         bool
	Connected      utils.Waiter
}
""",
    """	cameras        map[string]*MQTTCameraClient // sessionId -> camera
	closed         bool
	Connected      utils.Waiter

	// shared connection (patch)
	key   string
	refs  int
	camMu sync.Mutex
}

// One MQTT connection per account, shared by every stream (patch). Tuya keeps one
// connection per account: a new one makes the broker drop the previous.
var (
	sharedMqttMu sync.Mutex
	sharedMqtt   = map[string]*MQTTClient{}
)

// mqttReady tells whether a shared connection can be handed to one more stream.
func mqttReady(c *MQTTClient) bool {
	if !c.mqtt.IsConnectionOpen() {
		return false
	}
	ch := c.Connected.WaitChan()
	if ch == nil {
		return c.Connected.Wait() == nil
	}
	select {
	case err := <-ch:
		return err == nil
	case <-time.After(15 * time.Second):
		return false
	}
}

// SharedMqttClient returns the account's MQTT connection, opening it with open() only
// when there is none that works (patch).
func SharedMqttClient(key string, open func() (*MQTTClient, error)) (*MQTTClient, error) {
	sharedMqttMu.Lock()
	defer sharedMqttMu.Unlock()

	if c, ok := sharedMqtt[key]; ok {
		if mqttReady(c) {
			c.refs++
			return c, nil
		}
		// broken: stop its auto-reconnect, or it would drop the new connection
		delete(sharedMqtt, key)
		c.closed = true
		c.mqtt.Disconnect(0)
	}

	c, err := open()
	if err != nil {
		return nil, err
	}
	c.key = key
	c.refs = 1
	sharedMqtt[key] = c
	return c, nil
}
""",
)
replace_once(
    """func (c *MQTTClient) Stop() {
	if c.mqtt != nil {
		c.mqtt.Disconnect(250)
		c.closed = true
	}
}
""",
    """func (c *MQTTClient) Stop() {
	sharedMqttMu.Lock()
	c.refs--
	last := c.refs <= 0
	if last && sharedMqtt[c.key] == c {
		delete(sharedMqtt, c.key)
	}
	sharedMqttMu.Unlock()

	if last && c.mqtt != nil {
		c.mqtt.Disconnect(250)
		c.closed = true
	}
}
""",
)
replace_once(
    """func (c *MQTTClient) AddCameraClient(sessionId string, cameraClient *MQTTCameraClient) {
	if c.cameras == nil {""",
    """func (c *MQTTClient) AddCameraClient(sessionId string, cameraClient *MQTTCameraClient) {
	c.camMu.Lock()
	defer c.camMu.Unlock()
	if c.cameras == nil {""",
)
replace_once(
    """func (c *MQTTClient) RemoveCameraClient(sessionId string) {
	if c.cameras == nil {""",
    """func (c *MQTTClient) RemoveCameraClient(sessionId string) {
	c.camMu.Lock()
	defer c.camMu.Unlock()
	if c.cameras == nil {""",
)
replace_once(
    """	core.Logger.Trace().Msgf("Subscribed")
	c.Connected.Done(nil)""",
    """	core.Logger.Trace().Msgf("Subscribed")
	c.closed = false
	c.Connected.Done(nil)""",
)
replace_once(
    "\tcameraClient, ok := c.cameras[sessionId]\n",
    "\tc.camMu.Lock()\n\tcameraClient, ok := c.cameras[sessionId]\n\tc.camMu.Unlock()\n",
)
save()

# --- pkg/rtsp/server.go ------------------------------------------------------------
load("pkg/rtsp/server.go")
replace_once(
    """			// Only stop if no clients are connected
			stream.mutex.Lock()
			clientCount := len(stream.clients)
			stream.mutex.Unlock()

			if clientCount == 0 {
				stream.stopStreamInternal()
			}
""",
    """			// A stream that lost its connection sends nothing any more: stop it and
			// let its clients reconnect to a fresh one (patch). While connecting,
			// startStream handles the failure.
			stream.mutex.Lock()
			if stream.active {
				stream.stopStreamInternal()
				stream.dropClients()
			} else if len(stream.clients) == 0 {
				stream.stopStreamInternal()
			}
			stream.mutex.Unlock()
""",
)
replace_once(
    """		core.Logger.Error().Err(err).Msg("Failed to start WebRTC bridge")
		cs.mutex.Lock()
		cs.stopStreamInternal()
		cs.mutex.Unlock()
""",
    """		core.Logger.Error().Err(err).Msg("Failed to start WebRTC bridge")
		cs.mutex.Lock()
		cs.stopStreamInternal()
		cs.dropClients()
		cs.mutex.Unlock()
""",
)
replace_once(
    """func (s *RTSPServer) removeStream(streamId string) {
	s.mutex.Lock()
	defer s.mutex.Unlock()

	if _, exists := s.streams[streamId]; exists {""",
    """// dropClients closes the RTSP connections of a stream that sends no video, so the
// clients reconnect at once instead of waiting for their own timeout (patch).
// The caller holds cs.mutex.
func (cs *CameraStream) dropClients() {
	for _, client := range cs.clients {
		client.conn.Close()
	}
}

func (s *RTSPServer) removeStream(streamId string, stream *CameraStream) {
	s.mutex.Lock()
	defer s.mutex.Unlock()

	if current, exists := s.streams[streamId]; exists && current == stream {""",
)
replace_once("cs.server.removeStream(cs.streamId)", "cs.server.removeStream(cs.streamId, cs)")
save()
