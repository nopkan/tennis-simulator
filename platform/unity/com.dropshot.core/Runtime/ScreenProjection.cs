using UnityEngine;

namespace DropShot.Core
{
    /// <summary>
    /// Off-axis (generalized perspective) projection so the projected image lines up with the real
    /// screen as seen from the player's eye (master context 11.3). The physical screen is the plane
    /// Unity z = 0, with its active area from RoomSpace.Room. Attach to the projector camera.
    /// Projector keystone/warp is separate and handled later (screen registration).
    /// </summary>
    [RequireComponent(typeof(Camera))]
    public sealed class ScreenProjection : MonoBehaviour
    {
        public float Near = 0.05f;
        public float Far = 200f;
        public bool FollowRoomConfig = true;
        public Vector3 EyeOverride = Vector3.zero; // used when FollowRoomConfig is false

        Camera _camera;

        void Awake() => _camera = GetComponent<Camera>();

        void LateUpdate()
        {
            var room = RoomSpace.Room;
            var eye = FollowRoomConfig ? RoomSpace.PlayerEyeUnity : EyeOverride;
            transform.SetPositionAndRotation(eye, Quaternion.identity); // looking +z, at the screen

            // Screen rectangle in Unity coordinates (plane z = 0).
            float left = room.ScreenLeftX - RoomSpace.ScreenCenterX;
            float right = left + room.ScreenWidth;
            float bottom = room.ScreenBottomZ - RoomSpace.FloorZ;
            float top = bottom + room.ScreenHeight;

            float distance = Mathf.Max(0.01f, -eye.z);
            float scale = Near / distance;
            _camera.projectionMatrix = Matrix4x4.Frustum(
                (left - eye.x) * scale,
                (right - eye.x) * scale,
                (bottom - eye.y) * scale,
                (top - eye.y) * scale,
                Near,
                Far);
        }
    }
}
