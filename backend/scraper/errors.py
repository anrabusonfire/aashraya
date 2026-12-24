class ScraperError(Exception):
    def __init__(self,code,message='',retryable=False,retry_after=None):
        self.code=code
        self.retryable=retryable
        self.retry_after=retry_after
        super().__init__(message or code)
