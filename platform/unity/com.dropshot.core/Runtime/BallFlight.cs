using System;
using UnityEngine;

namespace DropShot.Core
{
    /// <summary>
    /// Deterministic virtual ball: gravity + optional quadratic drag + simple bounce, integrated in FixedUpdate.
    /// No Rigidbody gravity (master context 11.3: never apply gravity twice). Units: metres, seconds.
    /// </summary>
    public sealed class BallFlight : MonoBehaviour
    {
        public string ShotId;
        public Vector3 Velocity;
        public float Gravity = 9.81f;
        public float DragK = 0f;          // 1/m, fit from recorded flights before claiming realism
        public float Restitution = 0.75f; // vertical, placeholder until court surface is measured
        public float Friction = 0.8f;     // horizontal velocity kept per bounce, placeholder
        public float Radius = 0.0335f;
        public float MaxLifetime = 6f;
        public float NetZ = float.NaN;    // Unity z of the net plane, if the game has one
        public float NetHeight = 0.914f;

        /// <summary>First contact with the court (Unity world position on y = 0).</summary>
        public event Action<BallFlight, Vector3> FirstBounce;
        /// <summary>Ball hit the net plane below NetHeight.</summary>
        public event Action<BallFlight, Vector3> HitNet;
        public event Action<BallFlight> Expired;

        public bool Bounced { get; private set; }
        public bool Netted { get; private set; }
        float _age;

        void FixedUpdate() => Step(Time.fixedDeltaTime);

        /// <summary>Catch up for measured transport/render delay (cap it and log it - never hide latency).</summary>
        public void Advance(float seconds, float maxCatchUp = 0.1f)
        {
            if (seconds > maxCatchUp)
            {
                Debug.LogWarning($"[DropShot] catch-up {seconds * 1000f:F0} ms capped to {maxCatchUp * 1000f:F0} ms");
                seconds = maxCatchUp;
            }
            const float dt = 0.002f;
            for (float t = 0; t < seconds; t += dt) Step(Mathf.Min(dt, seconds - t));
        }

        void Step(float dt)
        {
            if (Netted) return;
            var accel = new Vector3(0f, -Gravity, 0f) - DragK * Velocity.magnitude * Velocity;
            Velocity += accel * dt;
            var from = transform.position;
            var to = from + Velocity * dt;

            // Swept net test (thin plane at z = NetZ).
            if (!float.IsNaN(NetZ) && from.z < NetZ && to.z >= NetZ)
            {
                float f = (NetZ - from.z) / (to.z - from.z);
                var cross = Vector3.Lerp(from, to, f);
                if (cross.y < NetHeight + Radius)
                {
                    Netted = true;
                    transform.position = cross;
                    HitNet?.Invoke(this, cross);
                    return;
                }
            }

            if (to.y < Radius && Velocity.y < 0f)
            {
                float f = (from.y - Radius) / Mathf.Max(1e-6f, from.y - to.y);
                var contact = Vector3.Lerp(from, to, Mathf.Clamp01(f));
                to.y = Radius;
                if (!Bounced)
                {
                    Bounced = true;
                    FirstBounce?.Invoke(this, new Vector3(contact.x, 0f, contact.z));
                }
                Velocity = new Vector3(Velocity.x * Friction, -Velocity.y * Restitution, Velocity.z * Friction);
            }
            transform.position = to;

            _age += dt;
            if (_age > MaxLifetime)
            {
                Expired?.Invoke(this);
                Destroy(gameObject);
            }
        }
    }
}
