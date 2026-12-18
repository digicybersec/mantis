import sys
from copy import deepcopy
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch


def issuance(identifier):
    return {
        "id": identifier,
        "dns_names": ["example.org"],
        "tbs_sha256": f"tbs-{identifier}",
        "cert_sha256": f"cert-{identifier}",
        "pubkey_sha256": "shared-key",
        "issuer": {"name": "Example CA", "pubkey_sha256": "issuer-key"},
        "not_before": "2027-02-01T00:00:00Z",
        "not_after": "2027-05-01T00:00:00Z",
        "revoked": False,
        "revocation": None,
        "cert_der": f"der-{identifier}",
    }


class SSLMateTest(IsolatedAsyncioTestCase):
    async def test_mixed_issuances_reach_storage_with_distinct_ids(self):
        # The database module creates a MongoDB client at import time.
        with patch.dict(sys.modules, {"mantis.db.database": Mock()}):
            from mantis.modules.discovery.SSLMate import SSLMate

            scanner = SSLMate()
            scanner.org = "example"
            for expanded in (False, True):
                with self.subTest(expanded=expanded):
                    mtc = issuance("2")
                    mtc.update(tbs_sha256=None, cert_sha256=None, cert_der=None)
                    if expanded:
                        mtc["issuer"]["pubkey_der"] = None

                    records = [issuance("1"), mtc, issuance("3")]
                    payload = deepcopy(records)
                    if expanded:
                        payload[1].update(cert=None, pubkey_der=None, pubkey={"bit_length": None})
                    response = Mock()
                    response.json.return_value = payload

                    with patch("mantis.utils.crud_utils.add_assets_query") as insert:
                        await scanner.db_operations(scanner.parse_response(response))

                    insert.assert_awaited_once()
                    batch = insert.await_args.kwargs["asset_data"]
                    self.assertEqual([asset["_id"] for asset in batch], ["1", "2", "3"])
                    for asset, record in zip(batch, records):
                        expected = {k: v for k, v in record.items() if k != "id"}
                        self.assertEqual(asset["others"], expected)
