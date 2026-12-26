"""The machine log: one table, plain SQL."""

import sqlite3
from pathlib import Path

from stillspin.jobcard import JobCard

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS readings (
    id        INTEGER PRIMARY KEY,
    machine   TEXT NOT NULL,
    taken_at  TEXT NOT NULL,
    rpm       REAL NOT NULL,
    card_json TEXT NOT NULL
)
"""

INSERT_READING = """
INSERT INTO readings (machine, taken_at, rpm, card_json)
VALUES (?, ?, ?, ?)
"""

READINGS_OF_MACHINE = """
SELECT card_json
FROM readings
WHERE machine = ? COLLATE NOCASE
ORDER BY taken_at DESC, id DESC
"""

ALL_MACHINES = """
SELECT machine, COUNT(*) AS readings, MAX(taken_at) AS last_taken
FROM readings
GROUP BY machine COLLATE NOCASE
ORDER BY last_taken DESC
"""


class MachineLog:
    """Pass a path to keep the log on disk, or nothing to keep it in memory."""

    def __init__(self, path: Path | None = None) -> None:
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        # Streamlit may run each click on a new thread. One session never runs two at once.
        self._db = sqlite3.connect(path or ":memory:", check_same_thread=False)
        self._db.execute(CREATE_TABLE)

    def add(self, card: JobCard) -> None:
        with self._db:
            self._db.execute(
                INSERT_READING, (card.machine, card.taken_at, card.rpm, card.to_json())
            )

    def readings(self, machine: str) -> list[JobCard]:
        """Newest first."""
        rows = self._db.execute(READINGS_OF_MACHINE, (machine,))
        return [JobCard.from_json(card_json) for (card_json,) in rows]

    def machines(self) -> list[tuple[str, int, str]]:
        """Name, number of readings and the date of the last one."""
        return list(self._db.execute(ALL_MACHINES))

    def close(self) -> None:
        self._db.close()
