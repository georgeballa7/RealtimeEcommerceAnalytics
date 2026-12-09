from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from ecommerce.application.use_cases.rds_controller import RdsController


@pytest.mark.parametrize("status", [
    "starting", "stopping", "backing-up", "modifying",
    "configuring-enhanced-monitoring", "resetting-master-credentials",
])
@pytest.mark.parametrize("pending", [True, False])
def test_transition_defers_without_resource_mutation(status, pending):
    db, ecs, index, control = Mock(), Mock(), Mock(), Mock()
    control.get_item.return_value = {"Item": {"schema_ready": True}}
    db.describe_db_instances.return_value = {
        "DBInstances": [{"DBInstanceStatus": status}]
    }
    index.query.return_value = {"Items": [{"id": "event"}] if pending else []}
    controller = RdsController(
        db=db, ecs=ecs, index=index, control=control,
        db_identifier="test", cluster="test", task_definition="test",
        subnets=[], security_groups=[], automatic_stop_enabled=True,
    )
    assert controller.advance(datetime(2026, 12, 9, tzinfo=timezone.utc)) == "rds_transitioning"
    db.start_db_instance.assert_not_called()
    db.stop_db_instance.assert_not_called()
    ecs.run_task.assert_not_called()
    assert control.update_item.call_count == 2
    assert control.update_item.call_args.kwargs["UpdateExpression"] == "REMOVE lease_token, lease_until"


def test_unknown_state_remains_fail_closed():
    db, ecs, index, control = Mock(), Mock(), Mock(), Mock()
    control.get_item.return_value = {"Item": {"schema_ready": True}}
    db.describe_db_instances.return_value = {
        "DBInstances": [{"DBInstanceStatus": "unexpected-state"}]
    }
    index.query.return_value = {"Items": [{"id": "event"}]}
    controller = RdsController(
        db=db, ecs=ecs, index=index, control=control,
        db_identifier="test", cluster="test", task_definition="test",
        subnets=[], security_groups=[], automatic_stop_enabled=True,
    )
    with pytest.raises(RuntimeError, match="Unexpected RDS status"):
        controller.advance(datetime(2026, 12, 9, tzinfo=timezone.utc))
    db.start_db_instance.assert_not_called()
    db.stop_db_instance.assert_not_called()
    ecs.run_task.assert_not_called()
    assert control.update_item.call_args.kwargs["UpdateExpression"] == "REMOVE lease_token, lease_until"
