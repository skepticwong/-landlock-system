# backend/routes/offers.py
"""
Offers API (see utils/offers.py for the rules).

  POST /api/listings/<id>/offers        buyer makes an offer {amount, completion_date?, conditions?}
  GET  /api/offers?role=buyer|seller    my offers (both sides when role is left out)
  GET  /api/offers/<id>                 one offer with its history
  POST /api/offers/<id>/<action>        accept | decline | counter | revise | withdraw | cancel
                                        {amount?, note?, conditions?, completion_date?}
"""
from flask import Blueprint, jsonify, request

from utils import offers as O
from utils.security import token_required

offers_bp = Blueprint("offers", __name__)
ACTIONS = ("accept", "decline", "counter", "revise", "withdraw", "cancel")


def _body():
    return request.get_json(silent=True) or {}


def _refused(exc):
    return jsonify({"error": str(exc), **exc.extra}), exc.status


@offers_bp.route("/api/listings/<int:listing_id>/offers", methods=["POST"])
@token_required
def make_offer(current_user, listing_id):
    try:
        offer = O.make_offer(listing_id, current_user.id, _body())
    except O.Refused as exc:
        return _refused(exc)
    return jsonify(O.payload(offer, current_user.id)), 201


@offers_bp.route("/api/offers", methods=["GET"])
@token_required
def my_offers(current_user):
    role = request.args.get("role")
    return jsonify(O.for_user(current_user.id, role if role in ("buyer", "seller") else None))


@offers_bp.route("/api/offers/<int:offer_id>", methods=["GET"])
@token_required
def get_offer(current_user, offer_id):
    O.tick()
    offer = O.get(offer_id)
    if not offer or current_user.id not in (offer["buyer_id"], offer["seller_id"]):
        return jsonify({"error": "Offer not found"}), 404
    return jsonify(O.payload(offer, current_user.id))


@offers_bp.route("/api/offers/<int:offer_id>/<action>", methods=["POST"])
@token_required
def respond(current_user, offer_id, action):
    if action not in ACTIONS:
        return jsonify({"error": "Unknown action"}), 404
    try:
        offer = O.respond(offer_id, current_user.id, action, _body())
    except O.Refused as exc:
        return _refused(exc)
    return jsonify(O.payload(offer, current_user.id))
