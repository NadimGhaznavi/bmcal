package js7.tests

import cats.effect.unsafe.IORuntime
import java.nio.file.Files
import js7.base.configutils.Configs.HoconStringInterpolator
import js7.base.io.file.FileUtils.syntax.*
import js7.base.problem.Checked.Ops
import js7.base.test.OurTestSuite
import js7.base.thread.CatsBlocking.syntax.*
import js7.base.time.ScalaTime.*
import js7.base.time.Timestamp
import js7.data.controller.ControllerCommand.GoOrder
import js7.data.workflow.position.Position
import js7.data.agent.AgentPath
import js7.data.order.{FreshOrder, Order, OrderId}
import js7.data.order.OrderEvent.{OrderAttached, OrderFinished}
import js7.data.workflow.{Workflow, WorkflowPath}
import js7.journal.file.JournalFiles.listJournalFiles
import js7.tests.jobs.EmptyJob
import js7.tests.testenv.DirectoryProviderForScalaTest

/** UC-001 / T1. DirectoryProvider installs the workflow only on its first start. */
final class BMCalMoveTest extends OurTestSuite, DirectoryProviderForScalaTest:
  private given IORuntime = ioRuntime
  private val agent = AgentPath("BMCal-Agent")
  private val workflow = Workflow.of(WorkflowPath("BMCalMove"), EmptyJob.execute(agent))
  protected val agentPaths = Seq(agent)
  protected val items = Seq(workflow)
  override protected val agentConfig = config"""
    js7.job.execution.signed-script-injection-allowed = yes
    """

  "recover the completed order and run the same workflow with empty scratch storage" in:
    assert(sys.env.contains("BMCAL_JOURNAL_PROPERTIES"))
    val before = FreshOrder(OrderId("before-move"), workflow.id.path)
    val due = Some(Timestamp.now + 3600.s)
    val pending = FreshOrder(OrderId("scheduled"), workflow.id.path, scheduledFor = due)
    val after = FreshOrder(OrderId("after-move"), workflow.id.path)
    directoryProvider.run: (controller, _) =>
      assert(controller.runOrder(before).last.value == OrderFinished())
      controller.addOrderBlocking(pending)
      controller.eventWatch.await[OrderAttached](_.key == pending.id)

    val bases = Seq(
      directoryProvider.controllerEnv.dataDir / "state" / "controller",
      directoryProvider.agentEnvs.head.dataDir / "state" / "agent")
    for base <- bases do
      val files = listJournalFiles(base)
      assert(files.nonEmpty)
      files.foreach(f => Files.delete(f.file))
      assert(listJournalFiles(base).isEmpty)

    directoryProvider.run: (controller, _) =>
      assert(controller.controllerState().idToOrder(before.id).state == Order.Finished)
      val recovered = controller.controllerState().idToOrder(pending.id)
      assert(recovered.isState[Order.Fresh] && recovered.scheduledFor == due)
      controller.api.executeCommand(GoOrder(pending.id, Position(0))).await(99.s).orThrow
      controller.eventWatch.await[OrderFinished](_.key == pending.id)
      assert(controller.runOrder(after).last.value == OrderFinished())
      assert(controller.controllerState().idToOrder.keySet == Set(before.id, pending.id, after.id))
