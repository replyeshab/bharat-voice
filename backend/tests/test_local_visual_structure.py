import json

from app.services.local_visual_understanding import _normalise_model_response


def test_visual_response_preserves_structured_diagram_nodes_and_edges():
    payload = {
        "description": "A block diagram with two labelled components.",
        "visible_labels": ["Input", "Filter"],
        "nodes": [
            {"id": "n1", "label": "Input", "kind": "block"},
            {"id": "n2", "label": "Filter", "kind": "block"},
        ],
        "edges": [
            {
                "from": "n1",
                "to": "n2",
                "label": "signal",
                "direction": "forward",
                "visual_evidence": "A visible arrow connects Input to Filter.",
            }
        ],
        "uncertainties": [],
    }

    result = _normalise_model_response(json.dumps(payload), "visual_description")

    assert result["diagram_nodes"] == [
        {"id": "n1", "label": "Input", "kind": "block"},
        {"id": "n2", "label": "Filter", "kind": "block"},
    ]
    assert result["diagram_edges"] == [
        {
            "from": "n1",
            "to": "n2",
            "visual_evidence": "A visible arrow connects Input to Filter.",
            "label": "signal",
            "direction": "forward",
        }
    ]


def test_visual_response_discards_edges_with_unknown_node_ids():
    payload = {
        "description": "A diagram with one component.",
        "nodes": [{"id": "n1", "label": "Input"}],
        "edges": [
            {
                "from": "n1",
                "to": "missing",
                "visual_evidence": "A purported connector.",
            }
        ],
        "uncertainties": [],
    }

    result = _normalise_model_response(json.dumps(payload), "visual_description")

    assert result["diagram_edges"] == []
    assert any("missing or invalid nodes" in item for item in result["uncertainties"])



def test_visual_response_preserves_chart_axes_series_and_only_legible_points():
    payload = {
        "description": "A two-series line chart.",
        "axes": [
            {"axis": "x", "label": "Time", "unit": "s"},
            {"axis": "y", "label": "Voltage", "unit": "V"},
        ],
        "series": [{"id": "s1", "label": "Measured", "legend_text": "Measured"}],
        "data_points": [
            {"series_id": "s1", "x": "0", "y": "1.2"},
            {"series_id": "s1", "x": "1", "y": "1.8"},
        ],
    }

    result = _normalise_model_response(json.dumps(payload), "visual_description")

    assert result["chart_axes"] == [
        {"axis": "x", "label": "Time", "unit": "s"},
        {"axis": "y", "label": "Voltage", "unit": "V"},
    ]
    assert result["chart_series"][0]["label"] == "Measured"
    assert len(result["chart_data_points"]) == 2


def test_chart_points_without_both_coordinates_are_discarded():
    payload = {
        "description": "A chart with an unreadable point.",
        "data_points": [{"x": "2", "y": None}],
    }

    result = _normalise_model_response(json.dumps(payload), "visual_description")

    assert result["chart_data_points"] == []
