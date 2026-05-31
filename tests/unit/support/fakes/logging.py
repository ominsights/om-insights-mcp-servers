class RecordingLogger:
	"""Small logger fake that captures structured log records."""

	def __init__(self):
		self.records = []

	def info(self, message, **kwargs):
		self.records.append(("info", message, kwargs))

	def debug(self, message, **kwargs):
		self.records.append(("debug", message, kwargs))

	def warning(self, message, **kwargs):
		self.records.append(("warning", message, kwargs))
