#!/usr/bin/env python3
# Collect server health metrics
from datetime import datetime
from zoneinfo import ZoneInfo

INTERVAL_MINUTES = 15
TimeZone = ZoneInfo("America/Phoenix")

def floor_to_interval(minutes = INTERVAL_MINUTES):
    currTime = datetime.now(TimeZone)
    boundaryMinute = currTime.minute - currTime.minute % 15
    return currTime.replace(minute = boundaryMinute, second = 0, microsecond = 0)
    

if __name__ == "__main__":
    print(floor_to_interval())
