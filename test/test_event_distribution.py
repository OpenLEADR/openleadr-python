# SPDX-FileCopyrightText: Contributors to OpenLEADR
#
# SPDX-License-Identifier: Apache-2.0

from openleadr import OpenADRClient, OpenADRServer, enable_default_logging, messaging, objects, utils
from openleadr.service.event_service import EventService
import pytest
import asyncio
import datetime
from functools import partial

enable_default_logging()

def on_create_party_registration(registration_info):
    print("Registered party")
    return 'ven123', 'reg123'

async def on_event(event):
    return 'optIn'

async def on_event_opt_in(event, future=None):
    if future and future.done() is False:
        future.set_result(event)
    return 'optIn'

async def on_update_event(event, futures):
    for future in futures:
        if future.done() is False:
            future.set_result(event)
            break
    return 'optIn'

async def on_event_opt_out(event, futures):
    for future in futures:
        if future.done() is False:
            future.set_result(event)
            break
    return 'optOut'

async def event_callback(ven_id, event_id, opt_type, future):
    if future.done() is False:
        future.set_result(opt_type)

@pytest.mark.asyncio
async def test_internal_message_queue():
    loop = asyncio.get_event_loop()
    client = OpenADRClient(ven_name='myven',
                           vtn_url='http://localhost:8080/OpenADR2/Simple/2.0b')
    client.add_handler('on_event', on_event)
    server = OpenADRServer(vtn_id='myvtn', requested_poll_freq=datetime.timedelta(seconds=1))
    server.add_handler('on_create_party_registration', on_create_party_registration)
    event_callback_future = loop.create_future()
    server.add_event(ven_id='ven123',
                     signal_name='simple',
                     signal_type='level',
                     intervals=[{'dtstart': datetime.datetime.now(datetime.timezone.utc),
                                 'duration': datetime.timedelta(seconds=3),
                                 'signal_payload': 1}],
                     callback=partial(event_callback, future=event_callback_future))

    await server.run_async()
    #await asyncio.sleep(1)
    await client.run()
    #await asyncio.sleep(1)
    status = await event_callback_future
    assert status == 'optIn'

    message_type, message_payload = await asyncio.wait_for(client.poll(), 0.5)
    assert message_type == 'oadrResponse'

    message_type, message_payload = await asyncio.wait_for(client.poll(), 0.5)
    assert message_type == 'oadrResponse'

    #await asyncio.sleep(1)  # Wait for the event to be completed
    await client.stop()
    await server.stop()

@pytest.mark.asyncio
async def test_request_event():
    loop = asyncio.get_event_loop()
    client = OpenADRClient(ven_name='myven',
                           vtn_url='http://localhost:8080/OpenADR2/Simple/2.0b')

    server = OpenADRServer(vtn_id='myvtn', requested_poll_freq=datetime.timedelta(seconds=1))
    server.add_handler('on_create_party_registration', on_create_party_registration)

    event_id = server.add_event(ven_id='ven123',
                                signal_name='simple',
                                signal_type='level',
                                intervals=[{'dtstart': datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=4),
                                            'duration': datetime.timedelta(seconds=2),
                                            'signal_payload': 1}],
                                ramp_up_period=datetime.timedelta(seconds=2),
                                callback=partial(event_callback))

    assert server.events['ven123'][0].event_descriptor.event_status == 'far'
    await server.run_async()
    await client.create_party_registration()
    message_type, message_payload = await client.request_event()
    assert message_type == 'oadrDistributeEvent'
    message_type, message_payload = await client.request_event()
    assert message_type == 'oadrDistributeEvent'
    await client.stop()
    await server.stop()


@pytest.mark.asyncio
async def test_raw_event():
    now = datetime.datetime.now(datetime.timezone.utc)
    server = OpenADRServer(vtn_id='myvtn')
    server.add_handler('on_create_party_registration', on_create_party_registration)
    event = objects.Event(event_descriptor=objects.EventDescriptor(event_id='event001',
                                                                   modification_number=0,
                                                                   event_status='far',
                                                                   market_context='http://marketcontext01'),
                          event_signals=[objects.EventSignal(signal_id='signal001',
                                                             signal_type='level',
                                                             signal_name='simple',
                                                             intervals=[objects.Interval(dtstart=now,
                                                                                         duration=datetime.timedelta(minutes=10),
                                                                                         signal_payload=1)]),
                                        objects.EventSignal(signal_id='signal002',
                                                            signal_type='price',
                                                            signal_name='ELECTRICITY_PRICE',
                                                            intervals=[objects.Interval(dtstart=now,
                                                                                        duration=datetime.timedelta(minutes=10),
                                                                                        signal_payload=1)])],
                          targets=[objects.Target(ven_id='ven123')])
    loop = asyncio.get_event_loop()
    event_callback_future = loop.create_future()
    server.add_raw_event(ven_id='ven123', event=event, callback=partial(event_callback, future=event_callback_future))

    on_event_future = loop.create_future()
    client = OpenADRClient(ven_name='myven',
                           vtn_url='http://localhost:8080/OpenADR2/Simple/2.0b')
    client.add_handler('on_event', partial(on_event_opt_in, future=on_event_future))

    await server.run_async()
    await client.run()
    event = await on_event_future
    assert len(event['event_signals']) == 2

    result = await event_callback_future
    assert result == 'optIn'

    await client.stop()
    await server.stop()


@pytest.mark.asyncio
async def test_create_event_with_future_as_callback():
    now = datetime.datetime.now(datetime.timezone.utc)
    server = OpenADRServer(vtn_id='myvtn')
    server.add_handler('on_create_party_registration', on_create_party_registration)
    event = objects.Event(event_descriptor=objects.EventDescriptor(event_id='event001',
                                                                   modification_number=0,
                                                                   event_status='far',
                                                                   market_context='http://marketcontext01'),
                          event_signals=[objects.EventSignal(signal_id='signal001',
                                                             signal_type='level',
                                                             signal_name='simple',
                                                             intervals=[objects.Interval(dtstart=now,
                                                                                         duration=datetime.timedelta(minutes=10),
                                                                                         signal_payload=1)]),
                                        objects.EventSignal(signal_id='signal002',
                                                            signal_type='price',
                                                            signal_name='ELECTRICITY_PRICE',
                                                            intervals=[objects.Interval(dtstart=now,
                                                                                        duration=datetime.timedelta(minutes=10),
                                                                                        signal_payload=1)])],
                          targets=[objects.Target(ven_id='ven123')])
    loop = asyncio.get_event_loop()
    event_callback_future = loop.create_future()
    server.add_raw_event(ven_id='ven123', event=event, callback=event_callback_future)

    on_event_future = loop.create_future()
    client = OpenADRClient(ven_name='myven',
                           vtn_url='http://localhost:8080/OpenADR2/Simple/2.0b')
    client.add_handler('on_event', partial(on_event_opt_in, future=on_event_future))

    await server.run_async()
    await client.run()
    event = await on_event_future
    assert len(event['event_signals']) == 2

    result = await event_callback_future
    assert result == 'optIn'
    await client.stop()
    await server.stop()

@pytest.mark.asyncio
async def test_multiple_events_in_queue():
    now = datetime.datetime.now(datetime.timezone.utc)
    server = OpenADRServer(vtn_id='myvtn')
    server.add_handler('on_create_party_registration', on_create_party_registration)

    loop = asyncio.get_event_loop()
    event_1_callback_future = loop.create_future()
    event_2_callback_future = loop.create_future()
    server.add_event(ven_id='ven123',
                     signal_name='simple',
                     signal_type='level',
                     intervals=[objects.Interval(dtstart=now,
                                                 duration=datetime.timedelta(seconds=1),
                                                 signal_payload=1)],
                     callback=event_1_callback_future)

    await server.run()

    on_event_future = loop.create_future()
    client = OpenADRClient(ven_name='ven123',
                           vtn_url='http://localhost:8080/OpenADR2/Simple/2.0b')
    await client.create_party_registration()
    response_type, response_payload = await client.request_event()
    assert response_type == 'oadrDistributeEvent'
    events = response_payload['events']
    assert len(events) == 1
    event_id = events[0]['event_descriptor']['event_id']
    request_id = response_payload['request_id']
    await client.created_event(request_id=request_id,
                               event_id=event_id,
                               opt_type='optIn',
                               modification_number=0)

    server.add_event(ven_id='ven123',
                     signal_name='simple',
                     signal_type='level',
                     intervals=[objects.Interval(dtstart=now + datetime.timedelta(seconds=1),
                                                 duration=datetime.timedelta(seconds=1),
                                                 signal_payload=1)],
                     callback=event_2_callback_future)
    response_type, response_payload = await client.request_event()
    assert response_type == 'oadrDistributeEvent'
    events = response_payload['events']

    # Assert that we still have two events in the response
    assert len(events) == 2

    # Wait one second and retrieve the events again
    await asyncio.sleep(1)
    response_type, response_payload = await client.request_event()
    assert response_type == 'oadrDistributeEvent'
    events = response_payload['events']
    assert len(events) == 2
    assert events[1]['event_descriptor']['event_status'] == 'completed'

    response_type, response_payload = await client.request_event()
    assert response_type == 'oadrDistributeEvent'
    events = response_payload['events']
    assert len(events) == 1
    await asyncio.sleep(1)

    response_type, response_payload = await client.request_event()
    assert response_type == 'oadrDistributeEvent'

    response_type, response_payload = await client.request_event()
    assert response_type == 'oadrResponse'

    await server.stop()

@pytest.mark.asyncio
async def test_client_event_cleanup():
    now = datetime.datetime.now(datetime.timezone.utc)
    server = OpenADRServer(vtn_id='myvtn')
    server.add_handler('on_create_party_registration', on_create_party_registration)

    loop = asyncio.get_event_loop()
    event_1_callback_future = loop.create_future()
    event_2_callback_future = loop.create_future()
    server.add_event(ven_id='ven123',
                     signal_name='simple',
                     signal_type='level',
                     intervals=[objects.Interval(dtstart=now,
                                                 duration=datetime.timedelta(seconds=1),
                                                 signal_payload=1)],
                     callback=event_1_callback_future)
    await server.run()

    client = OpenADRClient(ven_name='ven123',
                           vtn_url='http://localhost:8080/OpenADR2/Simple/2.0b')
    client.add_handler('on_event', on_event_opt_in)
    await client.run()
    await asyncio.sleep(0.5)
    assert len(client.received_events) == 1

    await asyncio.sleep(0.5)
    await client._event_cleanup()
    assert len(client.received_events) == 0

    await server.stop()
    await client.stop()


@pytest.mark.asyncio
async def test_cancel_event():
    async def opt_in_to_event(event, future=None):
        if future:
            future.set_result(True)
        return 'optIn'

    async def on_update_event(event, future=None):
        if future:
            future.set_result(event)
        return 'optIn'

    now = datetime.datetime.now(datetime.timezone.utc)
    server = OpenADRServer(vtn_id='myvtn', requested_poll_freq=datetime.timedelta(seconds=1))
    server.add_handler('on_create_party_registration', on_create_party_registration)

    loop = asyncio.get_event_loop()
    event_1_callback_future = loop.create_future()
    event_id = server.add_event(ven_id='ven123',
                                signal_name='simple',
                                signal_type='level',
                                intervals=[objects.Interval(dtstart=now,
                                                            duration=datetime.timedelta(seconds=60),
                                                            signal_payload=1)],
                                callback=event_1_callback_future,
                                response_required='always')
    await server.run()

    client = OpenADRClient(ven_name='ven123',
                           vtn_url='http://localhost:8080/OpenADR2/Simple/2.0b')
    client.add_handler('on_event', opt_in_to_event)
    cancel_future = loop.create_future()
    client.add_handler('on_update_event', partial(on_update_event, future=cancel_future))
    await client.run()
    await event_1_callback_future
    server.cancel_event('ven123', event_id)

    result = await cancel_future
    assert utils.getmember(result, 'event_descriptor.event_status') == 'cancelled'

    response_type, response_payload = await client.request_event()
    assert response_type == 'oadrResponse'

    await client._event_cleanup()

    assert len(client.responded_events) == 0
    assert len(client.received_events) == 0

    await server.stop()
    await client.stop()


@pytest.mark.asyncio
async def test_event_external_polling_function():
    async def opt_in_to_event(event, future=None):
        if future:
            future.set_result(True)
        return 'optIn'

    async def on_update_event(event, future=None):
        if future:
            future.set_result(event)
        return 'optIn'

    async def on_poll(ven_id, future=None):
        if future and not future.done():
            future.set_result(True)
            return objects.Event(event_descriptor=objects.EventDescriptor(event_id='event001',
                                                                       modification_number=0,
                                                                       event_status='far',
                                                                       market_context='http://marketcontext01'),
                              event_signals=[objects.EventSignal(signal_id='signal001',
                                                                 signal_type='level',
                                                                 signal_name='simple',
                                                                 intervals=[objects.Interval(dtstart=now,
                                                                                             duration=datetime.timedelta(minutes=10),
                                                                                             signal_payload=1)]),
                                            objects.EventSignal(signal_id='signal002',
                                                                signal_type='price',
                                                                signal_name='ELECTRICITY_PRICE',
                                                                intervals=[objects.Interval(dtstart=now,
                                                                                            duration=datetime.timedelta(minutes=10),
                                                                                            signal_payload=1)])],
                              targets=[objects.Target(ven_id=ven_id)])
        else:
            print("Returning None")
            return None

    loop = asyncio.get_event_loop()
    now = datetime.datetime.now(datetime.timezone.utc)
    server = OpenADRServer(vtn_id='myvtn', requested_poll_freq=datetime.timedelta(seconds=1))
    server.add_handler('on_create_party_registration', on_create_party_registration)
    poll_fut = loop.create_future()
    server.add_handler('on_poll', partial(on_poll, future=poll_fut))
    await server.run()

    client = OpenADRClient(ven_name='ven123',
                           vtn_url='http://localhost:8080/OpenADR2/Simple/2.0b')
    fut = loop.create_future()
    client.add_handler('on_event', partial(opt_in_to_event, future=fut))
    await client.run()
    await fut

    assert len(client.responded_events) == 1
    assert len(client.received_events) == 1

    await server.stop()
    await client.stop()


def _make_event_dict(event_id, dtstart, duration):
    return {'event_descriptor': {'event_id': event_id,
                                 'event_status': 'far',
                                 'modification_number': 0,
                                 'market_context': 'http://marketcontext01',
                                 'created_date_time': dtstart,
                                 'priority': 1},
            'active_period': {'dtstart': dtstart, 'duration': duration},
            'event_signals': [],
            'targets': [{'ven_id': 'ven123'}]}


async def _request_event_from_service(events):
    """Ask the event service directly for the events of ven123, return the response type, the event ids, and the queue."""
    service = EventService(vtn_id='myvtn', polling_method='internal')
    service.events = {'ven123': events}
    response_type, response_payload = await service.request_event({'ven_id': 'ven123'})
    event_ids = [event['event_descriptor']['event_id'] for event in response_payload.get('events', [])]
    return response_type, event_ids, service.events['ven123']


@pytest.mark.asyncio
async def test_request_event_single_completed_event_is_in_response():
    # Issue #175: the only event of the VEN is completed, it has to be sent one last time
    now = datetime.datetime.now(datetime.timezone.utc)
    completed = _make_event_dict('event001', now - datetime.timedelta(hours=2), datetime.timedelta(minutes=30))

    response_type, event_ids, queue = await _request_event_from_service([completed])

    assert response_type == 'oadrDistributeEvent'
    assert event_ids == ['event001']
    # ... and then it is removed, so that it is not communicated again
    assert queue == []


@pytest.mark.asyncio
async def test_request_event_single_active_event_stays_queued():
    now = datetime.datetime.now(datetime.timezone.utc)
    active = _make_event_dict('event001', now - datetime.timedelta(minutes=1), datetime.timedelta(minutes=30))

    response_type, event_ids, queue = await _request_event_from_service([active])

    assert response_type == 'oadrDistributeEvent'
    assert event_ids == ['event001']
    assert len(queue) == 1


@pytest.mark.asyncio
async def test_request_event_completed_and_active_event():
    now = datetime.datetime.now(datetime.timezone.utc)
    completed = _make_event_dict('completed001', now - datetime.timedelta(hours=2), datetime.timedelta(minutes=30))
    active = _make_event_dict('active001', now - datetime.timedelta(minutes=1), datetime.timedelta(minutes=30))

    response_type, event_ids, queue = await _request_event_from_service([completed, active])

    assert response_type == 'oadrDistributeEvent'
    assert sorted(event_ids) == ['active001', 'completed001']
    assert [event['event_descriptor']['event_id'] for event in queue] == ['active001']


@pytest.mark.asyncio
async def test_request_event_single_completed_event_through_the_client():
    now = datetime.datetime.now(datetime.timezone.utc)
    server = OpenADRServer(vtn_id='myvtn')
    server.add_handler('on_create_party_registration', on_create_party_registration)
    server.add_event(ven_id='ven123',
                     signal_name='simple',
                     signal_type='level',
                     intervals=[objects.Interval(dtstart=now - datetime.timedelta(minutes=10),
                                                 duration=datetime.timedelta(minutes=1),
                                                 signal_payload=1)])
    await server.run()
    client = OpenADRClient(ven_name='ven123',
                           vtn_url='http://localhost:8080/OpenADR2/Simple/2.0b')
    await client.create_party_registration()

    response_type, response_payload = await client.request_event()
    assert response_type == 'oadrDistributeEvent'
    assert len(response_payload['events']) == 1
    assert response_payload['events'][0]['event_descriptor']['event_status'] == 'completed'

    # The completed event was communicated once, there is nothing left to send
    response_type, response_payload = await client.request_event()
    assert response_type == 'oadrResponse'

    await client.stop()
    await server.stop()

@pytest.mark.asyncio
async def test_add_event_keeps_active_period_options():
    server = OpenADRServer(vtn_id='myvtn')
    server.add_event(ven_id='ven123',
                     signal_name='simple',
                     signal_type='level',
                     intervals=[{'dtstart': datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1),
                                 'duration': datetime.timedelta(minutes=10),
                                 'signal_payload': 1}],
                     notification_period=datetime.timedelta(minutes=10),
                     ramp_up_period=datetime.timedelta(minutes=5),
                     recovery_period=datetime.timedelta(minutes=2),
                     response_required='never')

    event = server.events['ven123'][0]
    assert event.active_period.notification_period == datetime.timedelta(minutes=10)
    assert event.active_period.ramp_up_period == datetime.timedelta(minutes=5)
    assert event.active_period.recovery_period == datetime.timedelta(minutes=2)

    message = messaging.create_message('oadrDistributeEvent',
                                       request_id=utils.generate_id(),
                                       response={'request_id': 123, 'response_code': 200, 'response_description': 'OK'},
                                       events=[event],
                                       vtn_id='myvtn')
    message_type, payload = messaging.parse_message(message)
    active_period = payload['events'][0]['active_period']
    assert active_period['notification'] == datetime.timedelta(minutes=10)
    assert active_period['ramp_up'] == datetime.timedelta(minutes=5)
    assert active_period['recovery'] == datetime.timedelta(minutes=2)


@pytest.mark.asyncio
async def test_add_raw_event_keeps_given_active_period():
    now = datetime.datetime.now(datetime.timezone.utc)
    server = OpenADRServer(vtn_id='myvtn')
    event = {'event_descriptor': {'event_id': 'event001',
                                  'modification_number': 0,
                                  'market_context': 'http://marketcontext01'},
             'event_signals': [{'signal_id': 'signal001',
                                'signal_type': 'level',
                                'signal_name': 'simple',
                                'intervals': [{'dtstart': now,
                                               'duration': datetime.timedelta(minutes=10),
                                               'signal_payload': 1}]}],
             'targets': [{'ven_id': 'ven123'}],
             'active_period': {'dtstart': now,
                               'duration': datetime.timedelta(minutes=10),
                               'notification_period': datetime.timedelta(minutes=10)},
             'response_required': 'never'}
    server.add_raw_event(ven_id='ven123', event=event)

    active_period = server.events['ven123'][0]['active_period']
    assert active_period['notification_period'] == datetime.timedelta(minutes=10)
