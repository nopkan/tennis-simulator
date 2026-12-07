"""Drop Shot shared platform library.

Every service and every game depends on this package. It owns:

- ``config``     - repo root discovery and ``config/*.yaml`` loading
- ``events``     - versioned event contracts (the single source of truth for message shapes)
- ``bus``        - thin NATS wrapper that publishes/subscribes typed events
- ``service``    - standard FastAPI service runtime (health, heartbeat, graceful shutdown)
- ``games``      - game manifest model and discovery under ``games/``
- ``supervisor`` - local process supervisor that runs NATS, services and the active game
"""

__version__ = "0.1.0"
