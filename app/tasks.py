"""In-memory task registry for storing task state. Thread-safe."""
import time
from dataclasses import dataclass, field
from typing import Optional
import threading


@dataclass
class Task:
    task_id: str
    status: str  # "pending", "processing", "completed", "failed"
    text: str = ""
    voice: str = "af_bella"
    speed: float = 1.0
    title: str = ""
    mp3_path: Optional[str] = None
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)


class TaskStore:
    def __init__(self):
        self._tasks: dict[str, Task] = {}
        self._lock = threading.Lock()

    def create(self, task_id: str, text: str, voice: str, speed: float, title: str) -> Task:
        with self._lock:
            task = Task(task_id=task_id, status="pending", text=text, voice=voice, speed=speed, title=title)
            self._tasks[task_id] = task
            return task

    def get(self, task_id: str) -> Optional[Task]:
        with self._lock:
            return self._tasks.get(task_id)

    def update_status(self, task_id: str, status: str, **kwargs) -> None:
        with self._lock:
            task = self._tasks.get(task_id)
            if task:
                task.status = status
                for k, v in kwargs.items():
                    setattr(task, k, v)

    def set_status(self, task_id: str, status: str) -> None:
        """Alias used by the worker loop."""
        self.update_status(task_id, status)

    def set_completed(self, task_id: str, mp3_path: str) -> None:
        self.update_status(task_id, "completed", mp3_path=mp3_path)

    def set_failed(self, task_id: str, error: str) -> None:
        self.update_status(task_id, "failed", error=error)

    def cleanup(self, max_age: float = 3600) -> None:
        """Remove tasks older than max_age seconds."""
        now = time.time()
        with self._lock:
            expired = [tid for tid, t in self._tasks.items() if now - t.created_at > max_age]
            for tid in expired:
                del self._tasks[tid]


store = TaskStore()
