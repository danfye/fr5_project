"""Theory-only import placeholder. Robot status access is unavailable."""


class RobotStatusPkg:
    def __init__(self, *args, **kwargs):
        raise RuntimeError("Robot status access is unavailable in the virtual-only recovery environment")
