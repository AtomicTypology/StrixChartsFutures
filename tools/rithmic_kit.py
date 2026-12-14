"""Compile the read-only diagnostic schemas from the user's private R|Protocol ZIP."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
from grpc_tools import protoc

ROOT = "0.91.0.0/"
TEMPLATES = {
    0: "base",
    10: "request_login", 11: "response_login", 12: "request_logout",
    16: "request_rithmic_system_info", 17: "response_rithmic_system_info",
    18: "request_heartbeat", 100: "request_market_data_update",
    101: "response_market_data_update", 113: "request_front_month_contract",
    114: "response_front_month_contract", 156: "order_book",
    109: "request_search_symbols", 110: "response_search_symbols",
    151: "best_bid_offer",
    342: "request_list_exchange_permissions", 343: "response_list_exchange_permissions",
    500: "request_list_unaccepted_agreements", 501: "response_list_unaccepted_agreements",
    3516: "request_user_entitlements", 3517: "response_user_entitlements",
}


def load():
    if not os.getenv("RITHMIC_KIT"):
        raise SystemExit("Set RITHMIC_KIT to the private RProtocolAPI 0.91.0.0 ZIP path")
    with ZipFile(os.environ["RITHMIC_KIT"]) as kit, TemporaryDirectory() as folder:
        target = Path(folder)
        cert = kit.read(ROOT + "etc/rithmic_ssl_cert_auth_params").decode("ascii")
        files = [name + ".proto" for name in TEMPLATES.values()]
        for name in files:
            directory = "samples/samples.py/" if name == "base.proto" else "proto/"
            (target / name).write_bytes(b'syntax = "proto2";\n' + kit.read(ROOT + directory + name))
        output = target / "messages.bin"
        if protoc.main(["protoc", "-I" + folder, f"--descriptor_set_out={output}", *files]):
            raise ValueError("Could not compile market-data schemas")
        descriptors = descriptor_pb2.FileDescriptorSet.FromString(output.read_bytes())
    pool = descriptor_pool.DescriptorPool()
    for file in descriptors.file:
        pool.Add(file)
    types = {}
    for key, name in TEMPLATES.items():
        descriptor, = pool.FindFileByName(name + ".proto").message_types_by_name.values()
        types[key] = message_factory.GetMessageClass(descriptor)
    return cert, types


CERT, TYPES = load()
