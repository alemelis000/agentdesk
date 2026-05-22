from typing import Annotated, Literal

from pydantic import BaseModel, Field


class FileNode(BaseModel):
    name: str
    path: str
    type: Literal["file", "folder"]
    children: list["FileNode"] | None = None
    locked: bool = False


class OpenFile(BaseModel):
    path: str
    name: str
    language: str
    content: str


class Snapshot(BaseModel):
    id: str
    label: str
    timestamp: str
    state: Literal["done", "now", "future"] = "done"
    hash: str | None = None


class GuardrailEvent(BaseModel):
    id: str
    command: str
    reason: str
    policy: str = "builtin"


class GuardrailResult(BaseModel):
    blocked: bool
    reason: str = ""
    policy_source: str = "builtin"


class Resources(BaseModel):
    cpu: float
    ramMb: float
    credits: int | None = None


class A11yViolation(BaseModel):
    id: str
    impact: str
    description: str
    nodes: int


class DomElement(BaseModel):
    tag: str
    text: str = ""
    attrs: dict[str, str] = Field(default_factory=dict)
    children_count: int = 0


class BrowserPreview(BaseModel):
    url: str
    screenshot: str | None = None
    updatedAt: str | None = None
    status: Literal["waiting", "live", "stale"] = "waiting"
    title: str = ""
    dom_summary: str = ""
    console_errors: list[str] = Field(default_factory=list)
    error_stacks: list[str] = Field(default_factory=list)
    network_blocked: list[str] = Field(default_factory=list)
    # multi-viewport: {"desktop": "data:image/png;base64,...", "tablet": ..., "mobile": ...}
    viewports: dict[str, str] | None = None
    # accessibility violations from axe-core subset
    a11y_violations: list[A11yViolation] | None = None
    # structured interactive elements for semantic diff
    interactive_elements: list[DomElement] | None = None


class SandboxSession(BaseModel):
    id: str
    project_dir: str
    target_url: str = ""
    status: Literal["idle", "running", "waiting_approval", "error"] = "running"
    mocking_enabled: bool = False


class ReadFileRequest(BaseModel):
    path: str


class WriteFileRequest(BaseModel):
    path: str
    content: str


class ExecuteCommandRequest(BaseModel):
    command: str
    timeout: int = Field(default=30, ge=1, le=600, description="Timeout in seconds (1–600). Default 30.")
    workdir: str = "/workspace"


class ExecuteCommandResponse(BaseModel):
    stdout: str
    stderr: str
    exit_code: int
    duration_ms: int
    compressed: bool = False
    repo_map: str = ""
    snapshot_created: bool = False
    snapshot_hash: str | None = None


class ToggleMockingRequest(BaseModel):
    enabled: bool


class GuardrailResponseRequest(BaseModel):
    allow: bool


class BrowserActionRequest(BaseModel):
    url: str = ""
    action: Literal[
        "screenshot", "navigate", "click", "click_xy", "type", "scroll",
        "hover", "keypress", "select", "wait", "reload",
        "screenshot_responsive", "screenshot_element", "watch",
        "screenshot_a11y", "dom_snapshot",
    ] = "screenshot"
    selector: str | None = None
    text: str | None = None
    key: str | None = None
    value: str | None = None
    x: float | None = None
    y: float | None = None
    scroll_y: int = 600
    timeout_ms: int = Field(default=10_000, ge=500, le=60_000)
    full_page: bool = True


class ScreenshotRequest(BaseModel):
    url: str = ""


class FrontendCommand(BaseModel):
    type: str
    allow: bool | None = None
    hash: str | None = None
    enabled: bool | None = None
    path: str | None = None
    content: str | None = None
    data: str | None = None


class SandboxEvent(BaseModel):
    type: str
    payload: dict = Field(default_factory=dict)


EventPayload = Annotated[dict, Field(default_factory=dict)]
