from dataclasses import dataclass

from app.features.agent_memory import AgentMemory
from app.features.audit import AuditLog
from app.features.cassettes import CassetteStore
from app.features.context_engine import ContextEngine
from app.features.cost import CostTracker
from app.features.flows import FlowManager
from app.features.goal_checker import GoalChecker
from app.features.session_manager import SessionManager
from app.features.guardrails import GuardrailsEngine
from app.features.mocking import MockingEngine
from app.features.network_proxy import NetworkProxy
from app.features.observations import ObservationLog
from app.features.port_scanner import PortScanner
from app.features.recording import RecordingSession
from app.features.resources import ResourceMonitor
from app.features.snapshots import SnapshotManager
from app.features.test_runner import TestRunner
from app.features.usage import UsageTracker
from app.features.visual_regression import VisualRegressionManager
from app.features.webhooks import WebhookReceiver
from app.sandbox.browser import BrowserController
from app.sandbox.filesystem import WorkspaceFilesystem
from app.sandbox.manager import SandboxManager


@dataclass
class AppServices:
    sandbox: SandboxManager
    filesystem: WorkspaceFilesystem
    guardrails: GuardrailsEngine
    snapshots: SnapshotManager
    mocking: MockingEngine
    resources: ResourceMonitor
    browser: BrowserController
    audit: AuditLog
    usage: UsageTracker
    cost: CostTracker
    recording: RecordingSession
    network_proxy: NetworkProxy
    visual_regression: VisualRegressionManager
    observations: ObservationLog
    flows: FlowManager
    session_manager: SessionManager
    memory: AgentMemory
    goal_checker: GoalChecker
    cassettes: CassetteStore
    test_runner: TestRunner
    webhooks: WebhookReceiver
    port_scanner: PortScanner
    context: ContextEngine
