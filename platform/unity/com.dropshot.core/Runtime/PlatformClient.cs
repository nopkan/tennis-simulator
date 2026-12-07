using System;
using System.Collections.Concurrent;
using System.IO;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

namespace DropShot.Core
{
    /// <summary>
    /// Reliable link to the gateway (ws://127.0.0.1:8700/ws/unity). Reconnects forever.
    /// Events are raised on the Unity main thread from Update().
    /// </summary>
    public sealed class PlatformClient : MonoBehaviour
    {
        public string Url = "ws://127.0.0.1:8700/ws/unity";

        public event Action<Hello> HelloReceived;
        public event Action<GameActivated> GameActivated;
        public event Action<ShotHandoff> ShotHandoffReceived;
        public event Action<MachineStatus> MachineStatusReceived;
        public event Action<MachineAck> MachineAckReceived;
        public event Action<SessionControl> SessionControlReceived;
        /// <summary>Language, tablet count, controller URL and pairing PIN (platform.ui.state).</summary>
        public event Action<UiState> UiStateReceived;
        /// <summary>Every message, including game.* subjects from game services.</summary>
        public event Action<string, JToken> MessageReceived;

        public bool Connected => _ws != null && _ws.State == WebSocketState.Open;
        public Hello LastHello { get; private set; }
        public MachineStatus LastMachineStatus { get; private set; }
        public UiState LastUi { get; private set; } = new UiState();

        /// <summary>Gateway HTTP base (same host/port as the WebSocket), e.g. http://127.0.0.1:8700</summary>
        public string HttpBase
        {
            get
            {
                var uri = new Uri(Url);
                return $"http://{uri.Host}:{uri.Port}";
            }
        }

        static readonly JsonSerializerSettings SendSettings = new JsonSerializerSettings
        {
            NullValueHandling = NullValueHandling.Ignore,
        };

        readonly ConcurrentQueue<Envelope> _inbox = new ConcurrentQueue<Envelope>();
        readonly SemaphoreSlim _sendLock = new SemaphoreSlim(1, 1);
        CancellationTokenSource _cts;
        ClientWebSocket _ws;

        void OnEnable()
        {
            _cts = new CancellationTokenSource();
            _ = RunAsync(_cts.Token);
        }

        void OnDisable()
        {
            _cts?.Cancel();
            try { _ws?.Abort(); } catch { /* shutting down */ }
        }

        async Task RunAsync(CancellationToken ct)
        {
            while (!ct.IsCancellationRequested)
            {
                using (var ws = new ClientWebSocket())
                {
                    _ws = ws;
                    try
                    {
                        await ws.ConnectAsync(new Uri(Url), ct);
                        Debug.Log($"[DropShot] connected to {Url}");
                        await ReceiveLoop(ws, ct);
                    }
                    catch (Exception e) when (!ct.IsCancellationRequested)
                    {
                        Debug.LogWarning($"[DropShot] platform link: {e.Message}. Is `dropshot up` running?");
                    }
                    catch (Exception)
                    {
                        // cancelled
                    }
                    _ws = null;
                }
                try { await Task.Delay(1000, ct); } catch (TaskCanceledException) { break; }
            }
        }

        async Task ReceiveLoop(ClientWebSocket ws, CancellationToken ct)
        {
            var buffer = new byte[64 * 1024];
            using (var message = new MemoryStream())
            {
                while (ws.State == WebSocketState.Open && !ct.IsCancellationRequested)
                {
                    var result = await ws.ReceiveAsync(new ArraySegment<byte>(buffer), ct);
                    if (result.MessageType == WebSocketMessageType.Close) break;
                    message.Write(buffer, 0, result.Count);
                    if (!result.EndOfMessage) continue;
                    var text = Encoding.UTF8.GetString(message.GetBuffer(), 0, (int)message.Length);
                    message.SetLength(0);
                    try
                    {
                        var env = JsonConvert.DeserializeObject<Envelope>(text);
                        if (env != null) _inbox.Enqueue(env);
                    }
                    catch (JsonException e)
                    {
                        Debug.LogWarning($"[DropShot] bad message: {e.Message}");
                    }
                }
            }
        }

        void Update()
        {
            while (_inbox.TryDequeue(out var env)) Dispatch(env);
        }

        void Dispatch(Envelope env)
        {
            try
            {
                MessageReceived?.Invoke(env.Subject, env.Data);
                switch (env.Subject)
                {
                    case "platform.hello":
                        LastHello = env.Data.ToObject<Hello>();
                        RoomSpace.Configure(LastHello.Room);
                        if (LastHello.Ui != null) LastUi = LastHello.Ui;
                        HelloReceived?.Invoke(LastHello);
                        if (LastHello.Ui != null) UiStateReceived?.Invoke(LastUi);
                        break;
                    case "platform.ui.state":
                        LastUi = env.Data.ToObject<UiState>();
                        UiStateReceived?.Invoke(LastUi);
                        break;
                    case "platform.games.active":
                        GameActivated?.Invoke(env.Data.ToObject<GameActivated>());
                        break;
                    case "vision.shot.handoff":
                        ShotHandoffReceived?.Invoke(env.Data.ToObject<ShotHandoff>());
                        break;
                    case "machine.status":
                        LastMachineStatus = env.Data.ToObject<MachineStatus>();
                        MachineStatusReceived?.Invoke(LastMachineStatus);
                        break;
                    case "machine.ack":
                        MachineAckReceived?.Invoke(env.Data.ToObject<MachineAck>());
                        break;
                    case "session.control":
                        SessionControlReceived?.Invoke(env.Data.ToObject<SessionControl>());
                        break;
                }
            }
            catch (Exception e)
            {
                Debug.LogException(e);
            }
        }

        /// <summary>Publish to the bus. Unity may only publish game.* and session.control.</summary>
        public Task Publish(string subject, object data) => SendAsync(new { op = "publish", subject, data });

        public Task SendMachineCommand(MachineCommand command) => SendAsync(new { op = "machine", data = command });

        /// <summary>Also stream track.update over the WebSocket (UDP is the default, lower-latency path).</summary>
        public Task SetTrackStream(bool enabled) => SendAsync(new { op = "tracks", enabled });

        async Task SendAsync(object message)
        {
            var ws = _ws;
            if (ws == null || ws.State != WebSocketState.Open)
            {
                Debug.LogWarning("[DropShot] not connected; message dropped");
                return;
            }
            var bytes = Encoding.UTF8.GetBytes(JsonConvert.SerializeObject(message, SendSettings));
            await _sendLock.WaitAsync();
            try
            {
                await ws.SendAsync(new ArraySegment<byte>(bytes), WebSocketMessageType.Text, true, CancellationToken.None);
            }
            finally
            {
                _sendLock.Release();
            }
        }
    }
}
