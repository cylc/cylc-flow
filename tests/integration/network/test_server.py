# THIS FILE IS PART OF THE CYLC WORKFLOW ENGINE.
# Copyright (C) Earth Sciences New Zealand & British Crown (Met Office)
# & Contributors.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

import asyncio
import json
import logging
import pickle
from threading import BrokenBarrierError
from typing import Callable

import pytest

from cylc.flow import __version__ as CYLC_VERSION
from cylc.flow.data_store_mgr import WORKFLOW
from cylc.flow.network.server import PB_METHOD_MAP, WorkflowRuntimeServer
from cylc.flow.scheduler import Scheduler


@pytest.fixture(scope='module')
async def myflow(mod_flow, mod_scheduler, mod_run, mod_one_conf):
    id_ = mod_flow(mod_one_conf)
    schd = mod_scheduler(id_)
    async with mod_run(schd):
        yield schd


def test_graphql(myflow):
    """Test GraphQL endpoint method."""
    request_string = f'''
        query {{
            workflows(ids: ["{myflow.id}"]) {{
                id
            }}
        }}
    '''
    data = myflow.server.graphql(request_string)
    assert myflow.id == data['workflows'][0]['id']


def test_graphql_error(myflow):
    """Test GraphQL endpoint method."""
    request_string = f'''
        query {{
            workflows(ids: ["{myflow.id}"]) {{
                id
                notafield
                alsonotafield
            }}
        }}
    '''
    with pytest.raises(Exception) as excinfo:
        myflow.server.graphql(request_string)
        assert "Cannot query field 'notafield'" in excinfo
        assert "Cannot query field 'alsonotafield'" in excinfo


def test_pb_data_elements(myflow):
    """Test Protobuf elements endpoint method."""
    element_type = 'workflow'
    data = PB_METHOD_MAP['pb_data_elements'][element_type]()
    data.ParseFromString(
        myflow.server.pb_data_elements(element_type)
    )
    assert data.added.id == myflow.id


def test_pb_entire_workflow(myflow):
    """Test Protobuf entire workflow endpoint method."""
    data = PB_METHOD_MAP['pb_entire_workflow']()
    data.ParseFromString(
        myflow.server.pb_entire_workflow()
    )
    assert data.workflow.id == myflow.id


async def test_reqpub(
    one: Scheduler, start: Callable
):
    """Test the reqpub endpoint."""
    async with asyncio.timeout(5):
        async with start(one):
            # start with a message that works
            msg = {
                'command': 'reqpub',
                'user': 'bono',
                'args': {
                    'topic': 'ping',
                    'payload': 'pong'
                }
            }
            res = one.server.receiver(msg)
            assert not res.get('error')
            assert res['data'] == 'ping'
            await one._main_loop()
            assert (
                [(b'ping', b'pong', None)]
                in list(one.server.publish_queue.queue)
            )

            msg['args']['payload'] = 42.0
            res = one.server.receiver(msg)
            assert not res.get('error')
            await one._main_loop()
            assert (
                [(b'ping', pickle.dumps(42.0), None)]
                in list(one.server.publish_queue.queue)
            )

            msg['args']['payload'] = 'status'
            res = one.server.receiver(msg)
            assert not res.get('error')
            data = one.data_store_mgr.data[one.id]
            payload = json.dumps({
                'status': data[WORKFLOW].status,
                'status_msg': data[WORKFLOW].status_msg,
            })
            await one._main_loop()
            assert (
                [(b'ping', payload.encode('utf-8'), None)]
                in list(one.server.publish_queue.queue)
            )


async def test_stop(one: Scheduler, start):
    """Test stop."""
    async with start(one):
        assert one.server.thread.is_alive()
        assert one.server.publisher
        assert one.server.curve_auth.is_alive()
        async with asyncio.timeout(2):
            # Wait for the server to consume the STOP signal.
            # If it doesn't, the test will fail with a asyncio.timeout error.
            await one.server.stop('TESTING')
        assert not one.server.thread.is_alive()
        assert not one.server.publisher
        assert not one.server.curve_auth.is_alive()
        assert not one.server.loop.is_running()


@pytest.mark.filterwarnings(
    r"ignore:.*:pytest.PytestUnhandledThreadExceptionWarning"
)
async def test_broken_barrier_shutdown(
    one: Scheduler, start, monkeypatch: pytest.MonkeyPatch
):
    """Test that the server shuts down if the barrier is broken on startup.

    Broken barrier has been observed to happen if the scheduler host is sickly
    https://github.com/cylc/cylc-flow/issues/7425
    """
    class MockServer(WorkflowRuntimeServer):
        def start(self, barrier):
            barrier.abort()
            super().start(barrier)

    monkeypatch.setattr(
        'cylc.flow.scheduler.WorkflowRuntimeServer', MockServer
    )
    with pytest.raises(BrokenBarrierError):
        async with start(one):
            pass
    assert not one.server.thread.is_alive()


async def test_receiver_basic(one: Scheduler, start, log_filter):
    """Test the receiver with different message objects."""
    async with asyncio.timeout(5):
        async with start(one):
            # start with a message that works
            msg = {'command': 'api', 'user': 'bono', 'args': {}}
            res = one.server.receiver(msg)
            assert not res.get('error')
            assert res['data']
            assert res['cylc_version'] == CYLC_VERSION

            # simulate a command failure with the original message
            # (the one which worked earlier) - should error
            def _api(*args, **kwargs):
                raise Exception('oopsie')
            one.server.api = _api
            res = one.server.receiver(msg)
            assert res == {
                'error': {'message': 'oopsie'},
                'cylc_version': CYLC_VERSION,
            }
            assert log_filter(logging.ERROR, 'oopsie')


@pytest.mark.parametrize(
    'msg, expected',
    [
        pytest.param(
            {'user': 'bono', 'args': {}},
            "Request missing field 'command' required for"
            f" Cylc {CYLC_VERSION}",
            id='missing-command',
        ),
        pytest.param(
            {'command': 'foobar', 'user': 'bono', 'args': {}},
            f"No method by the name 'foobar' at Cylc {CYLC_VERSION}",
            id='bad-command',
        ),
    ],
)
async def test_receiver_bad_requests(one: Scheduler, start, msg, expected):
    """Test the receiver with different bad requests."""
    async with asyncio.timeout(5):
        async with start(one):
            res = one.server.receiver(msg)
            assert res == {
                'error': {'message': expected},
                'cylc_version': CYLC_VERSION,
            }


async def test_publish_before_shutdown(
    one: Scheduler, start: Callable
):
    """Test that the server publishes final deltas before shutting down."""
    async with start(one):
        one.server.publish_queue.put([(b'fake', b'blah')])
        await one.server.stop('i said stop!')
        assert not one.server.publish_queue.qsize()
