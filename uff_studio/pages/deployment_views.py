"""Read-only DAG and attempt timelines drawn from Host plan and event data."""

from graphlib import TopologicalSorter

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class PlanGraph(QWidget):
    def __init__(self, translate):
        super().__init__()
        self.text = translate
        self.tasks, self.points, self.states = (), {}, {}

    def show_plan(self, plan, states):
        if self.tasks == plan.tasks:
            if states != self.states:
                self.states = states
                self.update()
            return
        self.states = states
        self.tasks = plan.tasks
        self.points = {}
        graph = {task.id: [dep.task_id for dep in task.dependencies] for task in self.tasks}
        levels, rows = {}, {}
        for task_id in TopologicalSorter(graph).static_order():
            level = max((levels[dep] + 1 for dep in graph[task_id]), default=0)
            slot = rows.get(level, 0)
            levels[task_id], rows[level] = level, slot + 1
            self.points[task_id] = QRectF(18 + level * 184, 18 + slot * 70, 154, 52)
        self.setMinimumSize(12 + (max(rows, default=0) + 1) * 184, 18 + max(rows.values(), default=1) * 70)
        self.update()

    def clear(self):
        self.tasks, self.points, self.states = (), {}, {}
        self.setMinimumSize(0, 100)
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        palette = self.palette()
        painter.setPen(QPen(palette.mid().color(), 1.6))
        for task in self.tasks:
            here = self.points[task.id]
            for dep in task.dependencies:
                prior = self.points[dep.task_id]
                origin = QPointF(prior.right(), prior.center().y())
                target = QPointF(here.left(), here.center().y())
                mid = (origin.x() + target.x()) / 2
                path = QPainterPath(origin)
                path.cubicTo(mid, origin.y(), mid, target.y(), target.x(), target.y())
                painter.drawPath(path)
        for task in self.tasks:
            rect = self.points[task.id]
            painter.setPen(palette.mid().color())
            painter.setBrush(palette.alternateBase())
            painter.drawRoundedRect(rect, 6, 6)
            painter.setPen(palette.text().color())
            operation = self.text("stage_release" if task.operation == "release" else task.operation)
            caption = f"{task.job_id} · {operation}" if task.job_id else operation
            painter.drawText(rect.adjusted(8, 4, -8, -22), Qt.AlignVCenter,
                             painter.fontMetrics().elidedText(caption, Qt.ElideRight, 138))
            painter.setPen(palette.placeholderText().color())
            painter.drawText(rect.adjusted(8, 25, -8, -3), Qt.AlignVCenter,
                             self.text(self.states.get(task.id, "pending")))


class AttemptTimeline(QWidget):
    def __init__(self, translate):
        super().__init__()
        self.text = translate
        self.rows = ()
        self.setMinimumHeight(100)

    def show_intervals(self, intervals, visible):
        rows = tuple((task, start, end) for task, start, end in intervals if task in visible and start)
        if rows == self.rows:
            return
        self.rows = rows
        self.setMinimumHeight(max(100, len(self.rows) * 29 + 28))
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        palette = self.palette()
        painter.setPen(palette.text().color())
        if not self.rows:
            painter.drawText(self.rect().adjusted(12, 0, -12, 0), Qt.AlignVCenter, self.text("no_attempts"))
            return
        start = min(row[1] for row in self.rows)
        stop = max((end or begin) for _, begin, end in self.rows)
        span = max(1, stop - start)
        x0, width = 170, max(20, self.width() - 190)
        for index, (task, begin, end) in enumerate(self.rows):
            y = 8 + 29 * index
            painter.setPen(palette.text().color())
            painter.drawText(QRectF(10, y - 4, 146, 25), Qt.AlignVCenter,
                             painter.fontMetrics().elidedText(task, Qt.ElideRight, 145))
            x = x0 + (begin - start) * width / span
            bar = max(4, ((end or stop) - begin) * width / span)
            painter.fillRect(QRectF(x, y, bar, 14), palette.highlight() if end is None else palette.mid())
        painter.drawText(QRectF(x0, 10 + len(self.rows) * 29, width, 17),
                         Qt.AlignRight | Qt.AlignVCenter, f"{span / 1000:.2f} s")
