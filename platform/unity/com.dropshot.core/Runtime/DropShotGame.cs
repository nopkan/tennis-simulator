using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using UnityEngine;

namespace DropShot.Core
{
    /// <summary>Marks a game entry class. The id must equal games/&lt;id&gt;/game.yaml "id".</summary>
    [AttributeUsage(AttributeTargets.Class, Inherited = false)]
    public sealed class DropShotGameAttribute : Attribute
    {
        public string Id { get; }
        public DropShotGameAttribute(string id) => Id = id;
    }

    /// <summary>
    /// Base class for a game's Unity side. The GameHost creates it when the platform activates the game
    /// and destroys it on switch. Rules that don't need rendering belong in the game's Python service.
    /// </summary>
    public abstract class DropShotGameBase : MonoBehaviour
    {
        public string GameId { get; private set; }
        public string SessionId { get; private set; }
        protected GameHost Host { get; private set; }
        protected PlatformClient Platform => Host.Platform;

        readonly HashSet<string> _seenShots = new HashSet<string>();

        internal void Init(string id, GameHost host)
        {
            GameId = id;
            Host = host;
            SessionId = host.Platform.LastHello?.SessionId;
            OnActivated();
        }

        internal void Deactivate() => OnDeactivated();

        internal void HandleShot(ShotHandoff shot)
        {
            // Exactly one virtual ball per accepted shot (master context 11.2): dedupe on shot_id.
            if (shot == null || string.IsNullOrEmpty(shot.ShotId) || !_seenShots.Add(shot.ShotId)) return;
            OnShot(shot);
        }

        internal void HandleSession(SessionControl session)
        {
            SessionId = session.Action == "start" || session.Action == "resume" ? session.SessionId : null;
            OnSession(session);
        }

        protected virtual void OnActivated() { }
        protected virtual void OnDeactivated() { }
        protected virtual void OnShot(ShotHandoff shot) { }
        protected virtual void OnSession(SessionControl session) { }
        public virtual void OnTrackUpdate(TrackUpdate track) { }
        public virtual void OnMachineStatus(MachineStatus status) { }
        /// <summary>Messages from this game's own Python service (game.&lt;id&gt;.*).</summary>
        public virtual void OnGameMessage(string subject, Newtonsoft.Json.Linq.JToken data) { }

        protected Task PublishResult(GameShotResult result)
        {
            result.GameId = GameId;
            result.SessionId ??= SessionId;
            return Platform.Publish($"game.{GameId}.result", result);
        }

        protected Task PublishGameEvent(string name, object data) => Platform.Publish($"game.{GameId}.{name}", data);

        /// <summary>Ask the ball machine to do something. Refused unless the operator armed it and game.yaml allows feeds.</summary>
        protected Task RequestMachine(MachineCommand command)
        {
            command.RequestedBy = GameId;
            return Platform.SendMachineCommand(command);
        }
    }
}
