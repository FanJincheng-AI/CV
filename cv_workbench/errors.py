class WorkbenchError(Exception):
    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code = code
        self.details = details

    def result(self):
        return {"ok": False, "code": self.code, "message": str(self), "details": self.details}
