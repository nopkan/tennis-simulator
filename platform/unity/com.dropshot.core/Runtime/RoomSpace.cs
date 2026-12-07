using UnityEngine;

namespace DropShot.Core
{
    /// <summary>
    /// RoomXYZ_m (measurement frame) to Unity world. Master context section 3.2:
    ///   point:    (X - screenCenterX, Z - floorZ, -Y) + sceneOffset
    ///   velocity: (vX, vZ, -vY)
    /// Unity: X right, Y up, Z forward INTO the virtual court. The physical screen plane is Unity z = 0;
    /// the real player stands at Unity z = -baselineY. Never hardcode this elsewhere.
    /// </summary>
    public static class RoomSpace
    {
        public static float ScreenCenterX = 3.25f;
        public static float FloorZ = 0f;
        public static float BaselineY = 10f;
        public static Vector3 SceneOffset = Vector3.zero;
        public static RoomInfo Room = new RoomInfo();

        public static void Configure(RoomInfo room)
        {
            if (room == null) return;
            Room = room;
            ScreenCenterX = room.ScreenCenterX;
            BaselineY = room.BaselineY;
        }

        /// <summary>Build a Vector3 from a JSON [x, y, z] array WITHOUT changing frames.</summary>
        public static Vector3 Vec(float[] a) =>
            a == null || a.Length < 3 ? Vector3.zero : new Vector3(a[0], a[1], a[2]);

        /// <summary>RoomXYZ point (x, y, z) -> Unity world position.</summary>
        public static Vector3 ToUnityPoint(Vector3 room) =>
            new Vector3(room.x - ScreenCenterX, room.z - FloorZ, -room.y) + SceneOffset;

        /// <summary>RoomXYZ velocity -> Unity world velocity.</summary>
        public static Vector3 ToUnityVelocity(Vector3 roomVelocity) =>
            new Vector3(roomVelocity.x, roomVelocity.z, -roomVelocity.y);

        /// <summary>Unity world position -> RoomXYZ point (inverse of ToUnityPoint).</summary>
        public static Vector3 ToRoomPoint(Vector3 unity)
        {
            var u = unity - SceneOffset;
            return new Vector3(u.x + ScreenCenterX, -u.z, u.y + FloorZ);
        }

        /// <summary>Player eye in Unity world (used by ScreenProjection).</summary>
        public static Vector3 PlayerEyeUnity =>
            ToUnityPoint(new Vector3(Room.PlayerX, Room.BaselineY, Room.EyeHeight));
    }
}
