"""Narrow Phase-A4 native lowering for deterministic cooperative SPSC actors.

The backend emits an embedded bounded FIFO, registered scheduler mailboxes,
and a deterministic ready queue. It admits fixed-width scalar payloads and
simple bonds composed of scalar fields, within a straight-line single-spawn
actor subset. Unsupported shapes fail closed rather than being stubbed.
"""
from __future__ import annotations

import re

from src.ast.nodes import ActDecl, Expr, Program, Stmt
from src.lower.lower import (
    LOWERING_SEMANTICS, NativeLoweringError, RangeProof, _emit_expr,
    _infer_expr_type, _intn_helpers, _safe_c_identifier, c_type,
    require_int_range_proof,
)

CONCURRENCY_LOWERING_SEMANTICS = "a4-cooperative-spsc-c-v1"
_SCALAR_PAYLOADS = {"Bool", "Int8", "Int16", "Int32", "Int64", "Int"}


def _channel_payload(type_name: str) -> str | None:
    match = re.fullmatch(r"channel<(.+)>", type_name or "")
    return match.group(1) if match else None


def _expr_has_concurrency(expr: Expr | None) -> bool:
    if expr is None:
        return False
    return expr.kind in {"channel", "send", "receive", "await"} or any(
        _expr_has_concurrency(child) for child in expr.children
    )


def contains_concurrency(statements: list[Stmt]) -> bool:
    for stmt in statements:
        if stmt.kind == "spawn" or _expr_has_concurrency(stmt.expr):
            return True
        if contains_concurrency(stmt.body):
            return True
        for _, arm in stmt.arms:
            if isinstance(arm, Expr) and _expr_has_concurrency(arm):
                return True
            if isinstance(arm, list) and contains_concurrency(arm):
                return True
    return False


class _Emitter:
    def __init__(
        self,
        act: ActDecl,
        program: Program,
        *,
        source_files_hash: str,
        dsa_semantics: str,
        range_proof: RangeProof | None,
        target: str,
    ):
        self.act = act
        self.program = program
        self.source_files_hash = source_files_hash
        self.dsa_semantics = dsa_semantics
        self.range_proof = range_proof
        self.target = target
        self.widths: set[int] = set()
        self.bonds = {bond.name: bond for bond in program.bonds}
        self.used_bonds: set[str] = set()
        self.env: dict[str, str] = {}
        self.channels: dict[str, str] = {}
        self.actor_contexts: list[str] = []
        self.actor_functions: list[str] = []
        self.actor_context_initializers: list[str] = []
        self.actor_counter = 0
        self.send_counter = 0

    def _ctype(self, type_name: str) -> str:
        if type_name in self.bonds:
            self.used_bonds.add(type_name)
            return "shera_bond_" + _safe_c_identifier(type_name)
        if type_name not in _SCALAR_PAYLOADS:
            raise NativeLoweringError(
                f"A4 native concurrency supports scalar values and simple bond handles, got {type_name}"
            )
        if type_name == "Int":
            require_int_range_proof(
                self.range_proof,
                source_files_hash=self.source_files_hash,
                dsa_semantics=self.dsa_semantics,
            )
            if self.range_proof.act_name != self.act.name:
                raise NativeLoweringError("A4 mathematical Int range proof belongs to another act")
        if type_name.startswith("Int") and type_name != "Int":
            self.widths.add(int(type_name[3:]))
        return c_type(
            type_name,
            self.range_proof,
            source_files_hash=self.source_files_hash,
            dsa_semantics=self.dsa_semantics,
        )

    @staticmethod
    def _channel_name(expr: Expr, channels: dict[str, str]) -> str:
        if expr.kind != "ident" or expr.value not in channels:
            raise NativeLoweringError(
                "A4 native channel operations require a named captured channel"
            )
        return _safe_c_identifier(expr.value)

    def _emit_await_receive(
        self,
        expr: Expr,
        env: dict[str, str],
        channels: dict[str, str],
        actor_id: str,
        *,
        child: bool,
        temporary: str,
    ) -> tuple[str, str, str]:
        operation = expr
        if operation.kind == "await":
            if expr.value is not None:
                raise NativeLoweringError(
                    "A4 native lowering does not yet implement on_cancel continuations"
                )
            if len(operation.children) != 1:
                raise NativeLoweringError("await must contain exactly one operation")
            operation = operation.children[0]
        if operation.kind != "receive" or len(operation.children) != 1:
            raise NativeLoweringError(
                "A4 native await currently admits only await receive[channel]"
            )
        channel_expr = operation.children[0]
        channel_name = self._channel_name(channel_expr, channels)
        channel_ref = channel_name if child else f"&{channel_name}"
        scheduler_ref = "scheduler" if child else "&scheduler"
        payload = channels[channel_expr.value]
        ctype = self._ctype(payload)
        code = (
            f"    {ctype} {temporary} = {{0}};\n"
            f"    int _shera_await_status_{temporary} = shera_scheduler_await_receive("
            f"{scheduler_ref}, {channel_ref}, {actor_id}, &{temporary}, sizeof({temporary}));\n"
            f"    if (_shera_await_status_{temporary} == SHERA_CHANNEL_PENDING) "
            "shera_native_fail(SHERA_EXIT_DEADLOCK);\n"
            f"    if (_shera_await_status_{temporary} != SHERA_CHANNEL_READY) "
            "shera_native_fail(SHERA_EXIT_INVALID_STATE);"
        )
        return code, temporary, payload

    def _emit_send(
        self, expr: Expr, env: dict[str, str], channel_name: str,
        payload: str, actor_id: str, *, child: bool = False,
    ) -> list[str]:
        channel_ref = channel_name if child else f"&{channel_name}"
        if payload in self.bonds:
            if expr.kind != "ident" or env.get(expr.value) != payload:
                raise NativeLoweringError(
                    f"channel<{payload}> bond send requires a direct owned binding"
                )
            name = _safe_c_identifier(expr.value)
            status = f"_shera_send_status_{self.send_counter}"
            self.send_counter += 1
            return [
                f"    int {status} = shera_channel_send({channel_ref}, &{name}, sizeof({name}), {actor_id});",
                f"    if ({status} == SHERA_CHANNEL_PENDING) shera_native_fail(SHERA_EXIT_CHANNEL_FULL);",
                f"    if ({status} != SHERA_CHANNEL_READY) shera_native_fail(SHERA_EXIT_INVALID_STATE);",
                f"    memset(&{name}, 0, sizeof({name}));",
            ]
        if payload not in _SCALAR_PAYLOADS:
            raise NativeLoweringError(f"unsupported A4 channel payload: {payload}")
        value_type = _infer_expr_type(expr, env, payload)
        if value_type != payload:
            raise NativeLoweringError(
                f"channel<{payload}> cannot send a {value_type} value"
            )
        value = _emit_expr(expr, env, payload)
        temporary = f"_shera_send_{self.send_counter}"
        status = f"_shera_send_status_{self.send_counter}"
        self.send_counter += 1
        ctype = self._ctype(payload)
        return [
            f"    {ctype} {temporary} = {value};",
            f"    int {status} = shera_channel_send({channel_ref}, &{temporary}, sizeof({temporary}), {actor_id});",
            f"    if ({status} == SHERA_CHANNEL_PENDING) shera_native_fail(SHERA_EXIT_CHANNEL_FULL);",
            f"    if ({status} != SHERA_CHANNEL_READY) shera_native_fail(SHERA_EXIT_INVALID_STATE);",
        ]

    def _emit_child(self, stmt: Stmt, index: int) -> tuple[str, str]:
        if not self.channels:
            raise NativeLoweringError("spawn requires at least one parent-owned channel")
        channel_fields = sorted(self.channels)
        moved_bonds: list[tuple[str, str]] = []
        local_env = {name: f"channel<{payload}>" for name, payload in self.channels.items()}
        for moved_name in stmt.moves:
            moved_type = self.env.get(moved_name)
            if moved_type not in self.bonds:
                raise NativeLoweringError(
                    f"spawn move {moved_name} must be a direct simple bond handle"
                )
            moved_bonds.append((moved_name, moved_type))
            local_env[moved_name] = moved_type
            self._ctype(moved_type)
        code: list[str] = []
        receive_count = 0
        local_names: set[str] = set()

        for position, child_stmt in enumerate(stmt.body):
            if child_stmt.kind == "hold":
                if not child_stmt.name or child_stmt.name in local_env or child_stmt.expr is None:
                    raise NativeLoweringError("A4 actor hold must declare a fresh local")
                typ = str(child_stmt.type) if child_stmt.type else _infer_expr_type(child_stmt.expr, local_env)
                if child_stmt.expr.kind == "await":
                    if position != 0 or receive_count:
                        raise NativeLoweringError(
                            "A4 actor await must be its first statement so a pending receive can resume safely"
                        )
                    receive_count += 1
                    operation = child_stmt.expr.children[0] if child_stmt.expr.children else None
                    if operation is None or operation.kind != "receive" or len(operation.children) != 1:
                        raise NativeLoweringError("A4 actor hold requires await receive[channel]")
                    receive_channel = operation.children[0]
                    if receive_channel.kind != "ident" or receive_channel.value not in self.channels:
                        raise NativeLoweringError("A4 actor receive must use a captured channel")
                    receive_payload = self.channels[receive_channel.value]
                    if typ != receive_payload:
                        raise NativeLoweringError(
                            f"A4 receive binding {typ} differs from channel payload {receive_payload}"
                        )
                    receive_code, value_expr, _ = self._emit_await_receive(
                        child_stmt.expr,
                        local_env,
                        self.channels,
                        "actor_id",
                        child=True,
                        temporary=f"_shera_received_actor_{index}",
                    )
                    code.append(receive_code)
                    code.append(
                        f"    {self._ctype(typ)} {_safe_c_identifier(child_stmt.name)} = {value_expr};"
                    )
                elif child_stmt.expr.kind == "receive":
                    raise NativeLoweringError("A4 native receive must be explicitly awaited")
                else:
                    inferred = _infer_expr_type(child_stmt.expr, local_env, typ)
                    if inferred != typ:
                        raise NativeLoweringError(
                            f"A4 actor hold {child_stmt.name} type mismatch: {inferred} != {typ}"
                        )
                    value = _emit_expr(child_stmt.expr, local_env, typ)
                    code.append(
                        f"    {self._ctype(typ)} {_safe_c_identifier(child_stmt.name)} = {value};"
                    )
                local_env[child_stmt.name] = typ
                local_names.add(child_stmt.name)
            elif (
                child_stmt.kind in ("expr", "flow_expr")
                and child_stmt.expr is not None
                and child_stmt.expr.kind == "send"
            ):
                send = child_stmt.expr
                if len(send.children) != 2:
                    raise NativeLoweringError("send expects exactly channel and payload")
                channel_name = self._channel_name(send.children[0], self.channels)
                payload = self.channels[send.children[0].value]
                code.extend(self._emit_send(
                    send.children[1], local_env, channel_name, payload, "actor_id", child=True
                ))
            elif child_stmt.kind == "give":
                raise NativeLoweringError(
                    "A4 child actors return values through a response channel, not parent give"
                )
            else:
                raise NativeLoweringError(
                    f"unsupported A4 spawned-actor statement: {child_stmt.kind}"
                )

        context_name = f"shera_actor_context_{index}"
        function_name = f"shera_actor_{index}"
        channel_context_fields = [
            f"    shera_channel *{_safe_c_identifier(name)};"
            for name in channel_fields
        ]
        bond_context_fields = [
            f"    {self._ctype(bond_type)} _move_{_safe_c_identifier(name)};"
            for name, bond_type in moved_bonds
        ]
        context_fields = "\n".join(channel_context_fields + bond_context_fields)
        self.actor_contexts.append(
            f"typedef struct {{\n{context_fields}\n}} {context_name};"
        )
        context_access_lines = [
            f"    shera_channel *{_safe_c_identifier(name)} = ctx->{_safe_c_identifier(name)};"
            for name in channel_fields
        ]
        for name, bond_type in moved_bonds:
            safe_name = _safe_c_identifier(name)
            context_access_lines.extend([
                f"    {self._ctype(bond_type)} {safe_name} = ctx->_move_{safe_name};",
                f"    memset(&ctx->_move_{safe_name}, 0, sizeof(ctx->_move_{safe_name}));",
            ])
        context_access = "\n".join(context_access_lines)
        function = (
            f"static int {function_name}(shera_scheduler *scheduler, void *opaque, int actor_id) {{\n"
            f"    {context_name} *ctx = ({context_name} *)opaque;\n"
            f"{context_access}\n"
            + "\n".join(code)
            + "\n    return 1;\n}\n"
        )
        self.actor_functions.append(function)
        initializer = (
            f"{context_name} actor_context_{index} = {{"
            + ", ".join(
                [f".{_safe_c_identifier(name)} = &{_safe_c_identifier(name)}"
                 for name in channel_fields]
                + [f"._move_{_safe_c_identifier(name)} = {_safe_c_identifier(name)}"
                   for name, _ in moved_bonds]
            )
            + "};"
        )
        self.actor_context_initializers.append(initializer)
        return function_name, initializer

    def _emit_root_block(self) -> list[str]:
        code: list[str] = []
        for stmt in self.act.body:
            if stmt.kind == "hold":
                if not stmt.name or stmt.name in self.env or stmt.expr is None:
                    raise NativeLoweringError("A4 root hold must declare a fresh local")
                if stmt.expr.kind == "channel":
                    payload = str(stmt.expr.value)
                    self._ctype(payload)
                    declared = str(stmt.type) if stmt.type else f"channel<{payload}>"
                    if declared != f"channel<{payload}>":
                        raise NativeLoweringError("channel initializer differs from declared channel<T>")
                    channel_name = _safe_c_identifier(stmt.name)
                    code.append(
                        f"    shera_channel {channel_name} = "
                        "{ .sender_owner = -1, .receiver_owner = -1 };"
                    )
                    code.append(
                        f"    if (!shera_scheduler_register_channel(&scheduler, &{channel_name})) "
                        "shera_native_fail(SHERA_EXIT_INVALID_STATE);"
                    )
                    self.channels[stmt.name] = payload
                    self.env[stmt.name] = declared
                elif stmt.expr.kind in ("await", "receive"):
                    operation = (
                        stmt.expr.children[0]
                        if stmt.expr.kind == "await" and stmt.expr.children
                        else stmt.expr
                    )
                    if operation is None or operation.kind != "receive" or len(operation.children) != 1:
                        raise NativeLoweringError("A4 root hold requires await receive[channel]")
                    channel_expr = operation.children[0]
                    if channel_expr.kind != "ident" or channel_expr.value not in self.channels:
                        raise NativeLoweringError("A4 root receive requires a local channel")
                    channel_name = self._channel_name(channel_expr, self.channels)
                    payload = self.channels[channel_expr.value]
                    typ = str(stmt.type) if stmt.type else payload
                    if typ != payload:
                        raise NativeLoweringError("A4 receive binding differs from channel payload")
                    temporary = f"_shera_received_root_{len(self.env)}"
                    if stmt.expr.kind == "await":
                        receive_code, value_expr, _ = self._emit_await_receive(
                            stmt.expr, self.env, self.channels, "0",
                            child=False, temporary=temporary,
                        )
                    else:
                        receive_status = f"_shera_receive_status_{len(self.env)}"
                        receive_code = (
                            f"    {self._ctype(typ)} {temporary} = {{0}};\n"
                            f"    int {receive_status} = shera_channel_receive(&{channel_name}, "
                            f"&{temporary}, sizeof({temporary}), 0);\n"
                            f"    if ({receive_status} != SHERA_CHANNEL_READY) "
                            "shera_native_fail(SHERA_EXIT_INVALID_STATE);"
                        )
                        value_expr = temporary
                    code.append(receive_code)
                    code.append(
                        f"    {self._ctype(typ)} {_safe_c_identifier(stmt.name)} = {value_expr};"
                    )
                    self.env[stmt.name] = typ
                # A direct receive is admitted only when a prior await has made
                # the producer's enqueue deterministic and visible.
                else:
                    typ = str(stmt.type) if stmt.type else _infer_expr_type(stmt.expr, self.env)
                    inferred = _infer_expr_type(stmt.expr, self.env, typ)
                    if inferred != typ:
                        raise NativeLoweringError(f"A4 root hold {stmt.name} type mismatch")
                    value = _emit_expr(stmt.expr, self.env, typ)
                    code.append(
                        f"    {self._ctype(typ)} {_safe_c_identifier(stmt.name)} = {value};"
                    )
                    self.env[stmt.name] = typ

            elif stmt.kind == "spawn":
                index = self.actor_counter
                self.actor_counter += 1
                function_name, initializer = self._emit_child(stmt, index)
                code.append(f"    {initializer}")
                for moved_name in stmt.moves:
                    safe_name = _safe_c_identifier(moved_name)
                    code.append(f"    memset(&{safe_name}, 0, sizeof({safe_name}));")
                code.append(
                    f"    if (!shera_scheduler_spawn(&scheduler, {function_name}, "
                    f"&actor_context_{index})) shera_native_fail(SHERA_EXIT_INVALID_STATE);"
                )

            elif (
                stmt.kind in ("expr", "flow_expr")
                and stmt.expr is not None
                and stmt.expr.kind == "send"
            ):
                send = stmt.expr
                if len(send.children) != 2:
                    raise NativeLoweringError("send expects exactly channel and payload")
                channel_name = self._channel_name(send.children[0], self.channels)
                payload = self.channels[send.children[0].value]
                code.extend(self._emit_send(
                    send.children[1], self.env, channel_name, payload, "0"
                ))

            elif stmt.kind == "give":
                if stmt.expr is None:
                    raise NativeLoweringError("give requires a result expression")
                return_type = str(self.act.return_type)
                inferred = _infer_expr_type(stmt.expr, self.env, return_type)
                if inferred != return_type:
                    raise NativeLoweringError(
                        f"A4 native return type mismatch: {inferred} != {return_type}"
                    )
                value = _emit_expr(stmt.expr, self.env, return_type)
                code.append(f"    {self._ctype(return_type)} shera_result = {value};")
                post_env = dict(self.env)
                post_env["result"] = return_type
                for vow in self.act.vows:
                    if _infer_expr_type(vow, post_env, "Bool") != "Bool":
                        raise NativeLoweringError("A4 vow must be Bool")
                    code.append(
                        f"    if (!({_emit_expr(vow, post_env, 'Bool')})) shera_native_fail(SHERA_EXIT_INVALID_STATE);"
                    )
                code.append("    if (!shera_scheduler_drain(&scheduler)) shera_native_fail(SHERA_EXIT_INVALID_STATE);")
                code.append("    return shera_result;")
            else:
                raise NativeLoweringError(f"unsupported A4 root statement: {stmt.kind}")
        return code

    def emit(self) -> str:
        if self.target != "native":
            raise NativeLoweringError("A4 cooperative concurrency lowering is native-only in Phase 1")
        if self.act.foreign:
            raise NativeLoweringError("A4 native concurrency does not lower foreign acts")
        if self.act.asks and any(
            expr.kind not in {"bool", "binary", "unary", "ident", "number"}
            for expr in self.act.asks
        ):
            raise NativeLoweringError("A4 native concurrency admits only simple scalar ask guards")
        if self.act.vows and any(
            expr.kind not in {"bool", "binary", "unary", "ident", "number"}
            for expr in self.act.vows
        ):
            raise NativeLoweringError("A4 native concurrency admits only simple scalar vow guards")
        for parameter in self.act.params:
            typ = str(parameter.type)
            if typ not in _SCALAR_PAYLOADS and typ not in self.bonds:
                raise NativeLoweringError(f"unsupported A4 native parameter type: {typ}")
            self.env[parameter.name] = typ
            self._ctype(typ)
        return_type = str(self.act.return_type)
        self._ctype(return_type)
        for ask in self.act.asks:
            if _infer_expr_type(ask, self.env, "Bool") != "Bool":
                raise NativeLoweringError("A4 ask must be Bool")

        body = self._emit_root_block()
        if not any(stmt.kind == "give" for stmt in self.act.body):
            raise NativeLoweringError("A4 native entry act must end with give")
        if len(self.actor_functions) > 8:
            raise NativeLoweringError("A4 native concurrency admits at most eight spawned actors")

        include_source = """#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>

enum { SHERA_EXIT_CHANNEL_FULL = 70, SHERA_EXIT_INVALID_STATE = 71, SHERA_EXIT_DEADLOCK = 72 };
enum { SHERA_CHANNEL_INVALID = -1, SHERA_CHANNEL_PENDING = 0, SHERA_CHANNEL_READY = 1 };
static void shera_native_fail(int code) { exit(code); }
static void shera_native_panic(void) { shera_native_fail(SHERA_EXIT_INVALID_STATE); }

#define SHERA_CHANNEL_CAPACITY 8
#define SHERA_CHANNEL_VALUE_BYTES 64
#define SHERA_ACTOR_CAPACITY 16

typedef struct {
    unsigned char values[SHERA_CHANNEL_CAPACITY][SHERA_CHANNEL_VALUE_BYTES];
    size_t sizes[SHERA_CHANNEL_CAPACITY];
    size_t head, tail, count;
    int sender_owner, receiver_owner;
} shera_channel;

typedef struct shera_scheduler shera_scheduler;
typedef int (*shera_actor_fn)(shera_scheduler *, void *, int);
typedef struct {
    shera_actor_fn function;
    void *context;
    int actor_id;
} shera_actor;

#define SHERA_MAILBOX_CAPACITY 16

struct shera_scheduler {
    shera_actor ready[SHERA_ACTOR_CAPACITY];
    shera_channel *mailbox[SHERA_MAILBOX_CAPACITY];
    size_t mailbox_count;
    size_t head, tail, count;
    int next_actor_id;
};

static int shera_scheduler_register_channel(
    shera_scheduler *scheduler, shera_channel *channel
) {
    if (scheduler->mailbox_count >= SHERA_MAILBOX_CAPACITY) return 0;
    scheduler->mailbox[scheduler->mailbox_count++] = channel;
    return 1;
}

static int shera_scheduler_enqueue(shera_scheduler *scheduler, shera_actor actor) {
    if (scheduler->count >= SHERA_ACTOR_CAPACITY) return 0;
    scheduler->ready[scheduler->tail] = actor;
    scheduler->tail = (scheduler->tail + 1) % SHERA_ACTOR_CAPACITY;
    scheduler->count++;
    return 1;
}

static int shera_scheduler_spawn(shera_scheduler *scheduler, shera_actor_fn function, void *context) {
    shera_actor actor;
    actor.function = function;
    actor.context = context;
    actor.actor_id = scheduler->next_actor_id++;
    return shera_scheduler_enqueue(scheduler, actor);
}

static int shera_scheduler_run_cycle(shera_scheduler *scheduler) {
    size_t batch = scheduler->count;
    int progressed = 0;
    for (size_t i = 0; i < batch; ++i) {
        shera_actor actor = scheduler->ready[scheduler->head];
        scheduler->head = (scheduler->head + 1) % SHERA_ACTOR_CAPACITY;
        scheduler->count--;
        int complete = actor.function(scheduler, actor.context, actor.actor_id);
        if (complete) progressed = 1;
        else if (!shera_scheduler_enqueue(scheduler, actor)) shera_native_fail(SHERA_EXIT_INVALID_STATE);
    }
    return progressed;
}

static int shera_scheduler_drain(shera_scheduler *scheduler) {
    while (scheduler->count) {
        if (!shera_scheduler_run_cycle(scheduler)) return 0;
    }
    return 1;
}

static void shera_claim_endpoint(int *owner, int actor_id) {
    if (*owner == -1) *owner = actor_id;
    else if (*owner != actor_id) shera_native_fail(SHERA_EXIT_INVALID_STATE);
}

static int shera_channel_send(
    shera_channel *channel, const void *value, size_t size, int actor_id
) {
    shera_claim_endpoint(&channel->sender_owner, actor_id);
    if (size == 0 || size > SHERA_CHANNEL_VALUE_BYTES) return SHERA_CHANNEL_INVALID;
    if (channel->count >= SHERA_CHANNEL_CAPACITY) return SHERA_CHANNEL_PENDING;
    memcpy(channel->values[channel->tail], value, size);
    channel->sizes[channel->tail] = size;
    channel->tail = (channel->tail + 1) % SHERA_CHANNEL_CAPACITY;
    channel->count++;
    return SHERA_CHANNEL_READY;
}

static int shera_channel_receive(
    shera_channel *channel, void *value, size_t size, int actor_id
) {
    shera_claim_endpoint(&channel->receiver_owner, actor_id);
    if (channel->count == 0) return SHERA_CHANNEL_PENDING;
    if (channel->sizes[channel->head] != size) return SHERA_CHANNEL_INVALID;
    memcpy(value, channel->values[channel->head], size);
    memset(channel->values[channel->head], 0, SHERA_CHANNEL_VALUE_BYTES);
    channel->sizes[channel->head] = 0;
    channel->head = (channel->head + 1) % SHERA_CHANNEL_CAPACITY;
    channel->count--;
    return SHERA_CHANNEL_READY;
}

static int shera_scheduler_await_receive(
    shera_scheduler *scheduler, shera_channel *channel, int actor_id,
    void *value, size_t size
) {
    for (;;) {
        int receive_status = shera_channel_receive(channel, value, size, actor_id);
        if (receive_status == SHERA_CHANNEL_READY) return SHERA_CHANNEL_READY;
        if (receive_status == SHERA_CHANNEL_INVALID) return SHERA_CHANNEL_INVALID;
        if (!scheduler->count || !shera_scheduler_run_cycle(scheduler)) {
            return SHERA_CHANNEL_PENDING;
        }
    }
}
"""
        bond_declarations = []
        for bond_name in sorted(self.used_bonds):
            bond = self.bonds[bond_name]
            fields = []
            for field in bond.fields:
                field_type = str(field.type)
                if field_type not in _SCALAR_PAYLOADS:
                    raise NativeLoweringError(
                        f"A4 simple bond {bond_name}.{field.name} has unsupported field type {field_type}; use Bool or fixed-width Int"
                    )
                field_ctype = self._ctype(field_type)
                fields.append(f"    {field_ctype} {_safe_c_identifier(field.name)};")
            if not fields:
                raise NativeLoweringError(f"A4 native bond {bond_name} must have at least one scalar field")
            bond_c_type = self._ctype(bond_name)
            bond_declarations.append(
                "typedef struct {\n" + "\n".join(fields)
                + f"\n}} {bond_c_type};"
            )
            bond_declarations.append(
                f'_Static_assert(sizeof({bond_c_type}) <= SHERA_CHANNEL_VALUE_BYTES, '
                f'"{bond_name} fits bounded channel payload storage");'
            )
        context_defs = "\n".join(self.actor_contexts)
        actor_defs = "\n".join(self.actor_functions)
        signature = ", ".join(
            f"{self._ctype(str(param.type))} {_safe_c_identifier(param.name)}"
            for param in self.act.params
        ) or "void"
        prologue = "\n".join(
            f"    {self._ctype(str(param.type))} _old_{_safe_c_identifier(param.name)} = "
            f"{_safe_c_identifier(param.name)};"
            for param in self.act.params if str(param.type) not in self.bonds
        )
        ask_checks = "\n".join(
            f"    if (!({_emit_expr(ask, self.env, 'Bool')})) shera_native_fail(SHERA_EXIT_INVALID_STATE);"
            for ask in self.act.asks
        )
        root_function = (
            f"{self._ctype(return_type)} shera_{_safe_c_identifier(self.act.name)}({signature}) {{\n"
            "    shera_scheduler scheduler = { .next_actor_id = 1 };\n"
            + prologue + "\n" + ask_checks + "\n" + "\n".join(body)
            + "\n}\n"
        )
        widths = "\n".join(
            f'_Static_assert(sizeof(int{width}_t) * CHAR_BIT == {width}, "Int{width} width");'
            for width in sorted(self.widths)
        )
        return (
            f"/* lowering_semantics={LOWERING_SEMANTICS}; "
            f"concurrency_lowering={CONCURRENCY_LOWERING_SEMANTICS}; "
            f"runtime=cooperative-bounded-spsc; source_files_hash={self.source_files_hash} */\n"
            + include_source + "\n" + widths + "\n"
            + _intn_helpers(self.widths) + "\n"
            + "\n".join(bond_declarations) + "\n"
            + context_defs + "\n" + actor_defs + "\n" + root_function
        )


def lower_native_concurrency_act(
    act: ActDecl,
    program: Program,
    *,
    source_files_hash: str,
    dsa_semantics: str,
    range_proof: RangeProof | None = None,
    semantic_proof=None,
    elide_guards: bool = False,
    target: str = "native",
) -> str:
    if semantic_proof is not None or elide_guards:
        raise NativeLoweringError(
            "A4 concurrency always retains runtime guards; proof-based guard elision is not admitted"
        )
    if not contains_concurrency(act.body):
        raise NativeLoweringError("A4 concurrency lowerer received an act without concurrency operations")
    return _Emitter(
        act,
        program,
        source_files_hash=source_files_hash,
        dsa_semantics=dsa_semantics,
        range_proof=range_proof,
        target=target,
    ).emit()
