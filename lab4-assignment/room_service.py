import asyncio
import os
import random
from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from typing import Dict
from observability import setup

app = FastAPI(title="Room Booking Service")
DELAY = float(os.getenv("ROOM_DELAY", "0"))
FAIL_RATE = float(os.getenv("ROOM_FAIL_RATE", "0")) 

@app.middleware("http")
async def slow_down_or_fail(request: Request, call_next):
    if DELAY > 0:
        await asyncio.sleep(DELAY)
    if random.random() < FAIL_RATE:
        raise RuntimeError("simulated bug in the Room Service")
    return await call_next(request)

log = setup(app, "rooms") 

class Room(BaseModel):
    id: str = Field(min_length=2, max_length=10, examples=["R101"])
    building: str = Field(min_length=2, max_length=50)
    capacity: int = Field(ge=1, le=500)

class Booking(BaseModel):
    room_id: str = Field(pattern=r"^[A-Z]\d{3}$")
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_hour: int = Field(ge=8, le=19)
    end_hour: int = Field(ge=9, le=20)
    purpose: str = Field(min_length=3)
    
    @field_validator("end_hour")
    @classmethod
    def check_end_hour(cls, v, values):
        if "start_hour" in values and v <= values["start_hour"]:
            raise ValueError("end_hour must be greater than start_hour")
        return v

rooms: Dict[str, Room] = {}
bookings: Dict[str, Booking] = {}

@app.post("/rooms", status_code=201)
def create_room(room: Room):
    if room.id in rooms:
        raise HTTPException(409, f"Room {room.id} already exists")
    rooms[room.id] = room
    log.info("room created", extra={"fields": {"id": room.id}})
    return room

@app.get("/rooms")
def list_rooms():
    return list(rooms.values())

@app.put("/bookings/{booking_id}")
def create_or_update_booking(booking_id: str, booking: Booking, response: Response):
    if booking.room_id not in rooms:
        raise HTTPException(404, f"Room {booking.room_id} does not exist")
    
    if booking_id in bookings and bookings[booking_id] == booking:
        response.status_code = 200
        return booking
            
    for b_id, existing in bookings.items():
        if b_id == booking_id:
            continue
        if existing.room_id == booking.room_id and existing.date == booking.date:
            if max(booking.start_hour, existing.start_hour) < min(booking.end_hour, existing.end_hour):
                raise HTTPException(409, "Booking time overlaps with an existing reservation")
    
    response.status_code = 200 if booking_id in bookings else 201
    bookings[booking_id] = booking
    log.info("booking saved", extra={"fields": {"booking_id": booking_id}})
    return booking