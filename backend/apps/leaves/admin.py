from django.contrib import admin

from . import models

for m in (models.PublicHoliday, models.WeeklyOff, models.LeaveType, models.LeaveBalance, models.LeaveRequest,
          models.ShiftOverride, models.DailyAttendancePolicy, models.AttendancePolicySettings):
    admin.site.register(m)
