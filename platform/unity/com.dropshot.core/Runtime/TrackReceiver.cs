using System;
using System.Collections.Concurrent;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using Newtonsoft.Json;
using UnityEngine;

namespace DropShot.Core
{
    /// <summary>
    /// High-rate disposable track samples over UDP (default 127.0.0.1:51001). Never score from these;
    /// scoring uses the reliable shot.handoff. Raised on the main thread.
    /// </summary>
    public sealed class TrackReceiver : MonoBehaviour
    {
        public int Port = 51001;
        public event Action<TrackUpdate> TrackReceived;
        public long Received { get; private set; }

        readonly ConcurrentQueue<TrackUpdate> _queue = new ConcurrentQueue<TrackUpdate>();
        UdpClient _udp;
        Thread _thread;
        volatile bool _running;

        void OnEnable()
        {
            try
            {
                _udp = new UdpClient(new IPEndPoint(IPAddress.Loopback, Port));
            }
            catch (SocketException e)
            {
                Debug.LogWarning($"[DropShot] UDP {Port} unavailable: {e.Message}");
                enabled = false;
                return;
            }
            _running = true;
            _thread = new Thread(Loop) { IsBackground = true, Name = "DropShot.TrackReceiver" };
            _thread.Start();
        }

        void Loop()
        {
            var remote = new IPEndPoint(IPAddress.Any, 0);
            while (_running)
            {
                try
                {
                    var data = _udp.Receive(ref remote);
                    var track = JsonConvert.DeserializeObject<TrackUpdate>(Encoding.UTF8.GetString(data));
                    if (track != null) _queue.Enqueue(track);
                }
                catch (SocketException) { if (!_running) break; }
                catch (ObjectDisposedException) { break; }
                catch (JsonException) { /* drop malformed datagram */ }
            }
        }

        void Update()
        {
            // Bound per-frame work; stale samples are worthless anyway.
            int budget = 512;
            while (budget-- > 0 && _queue.TryDequeue(out var track))
            {
                Received++;
                TrackReceived?.Invoke(track);
            }
        }

        void OnDisable()
        {
            _running = false;
            try { _udp?.Close(); } catch { /* shutting down */ }
            _thread?.Join(200);
            _udp = null;
        }
    }
}
