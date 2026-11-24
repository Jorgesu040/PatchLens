"""Responses adapters. Authentication is separate from binary analysis."""
import json
import os
from openai import APIError, OpenAI, omit
from openai.types.responses import Response, ResponseFunctionToolCall

from model_tools import aux_tools, companion_set, main_set

## Nota 
# response.output       # Mensajes, razonamiento y llamadas a herramientas.
# response.output_text  # Texto visible, si existe.
# response.status       # Estado de esa respuesta.
# response.usage        # Consumo.

DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"


def _slice_from_compaction(items: list) -> list:
    """Devuelve desde el último item `compaction` en adelante, o la lista completa si no hay."""
    for i in range(len(items) - 1, -1, -1):
        item = items[i]
        if (item.get("type") if isinstance(item, dict) else getattr(item, "type", None)) == "compaction":
            return list(items[i:])
    return list(items)


class ResponsesAdapter:
    def __init__(self, model, credential, base_url: str | None = None):
        self.model = model
        self.credential = credential
        self.base_url = (base_url or "").strip() or None
        self.logs = []
        self.iterations = {
            "iterations": 0,
            "max_iterations": 0}

        self.client = OpenAI(
            api_key=self.credential(),
            max_retries=5,
            timeout=120,
            **({"base_url": self.base_url} if self.base_url else {}),
        )

    def generate(self, history: list[dict], tools: list[dict], instructions: str = None, on_progress=lambda stage, msg: print(msg)) -> Response:
        """Genera una respuesta del modelo, permite la llamada a herramientas
        Args:
            history (list[dict]): Historial de mensajes.
            tools (list[dict]): Esquemas de herramientas.
            instructions (str, optional): Instrucciones para el modelo. Defaults to None.
        Returns:
            Response: Respuesta del modelo.
            
        Nota: Se usan streams para permitir el uso de cuentas de OpenAI en vez de solo la API Keys
        (Ref: https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference)
        """


        final_response = None
        completed_items = []
        self.client.api_key = self.credential()

        with self.client.responses.create(
            model=self.model,
            instructions=instructions,
            input=history,
            tools=tools,
            store=False,
            stream=True,
            context_management=(
                [{"type": "compaction"}]
                if (self.base_url is None or "api.openai.com" in self.base_url)
                else omit
            ),
        ) as stream:
            for event in stream:
                if event.type == "response.output_item.added":
                    if getattr(event.item, "phase", None) == "final_answer":
                        on_progress(4, "Redactando respuesta final...")
                    elif getattr(event.item, "type", None) == "reasoning":
                        on_progress(3, "Razonando sobre las evidencias...")
                    elif getattr(event.item, "type", None) == "compaction":
                        on_progress(3, "Compactando contexto de la conversación...")
                elif event.type == "response.compaction.compacting":
                    on_progress(3, "Compactando contexto de la conversación...")
                elif event.type == "response.output_item.done":
                    completed_items.append((event.output_index, event.item))
                elif event.type in ("response.completed", "response.failed", "response.incomplete",):
                    final_response = event.response
                elif event.type == "error":
                    code = getattr(event, "code", None) or "stream_error"
                    raise RuntimeError(f"Error durante la inferencia: {code}")

        if final_response is None:
            raise RuntimeError("El stream terminó sin una respuesta terminal.")

        # Reconstruir la salida final (eventos del stream + respuesta final)
        output = list(final_response.output)
        for index, item in completed_items:
            while len(output) <= index:
                output.append(None)
            output[index] = item
        final_response.output = [item for item in output if item is not None]

        return final_response


    def register_response(self, response: Response) -> None:
        """Registra la respuesta del modelo y el estado de las iteraciones.
        Args:
            response (Response): Respuesta del modelo.
        """
        self.logs.append({"response": response, "iterations": self.iterations.copy()})


    def check_limits(self) -> str | None:
        """Verifica si se han alcanzado los límites de iteración.
        Returns:
            str | None: Razón de detención si se alcanzan los límites, de lo contrario None.
        """
        if self.iterations["iterations"] >= self.iterations["max_iterations"]:
            return "max_iterations_reached"

        return None

    def error_detected(self, response: Response) -> tuple[bool, list[str]]:
        """Busca errores en la respuesta del modelo.
        Args:
            response (Response): Respuesta del modelo.
        Returns:
            tuple[bool, list[str]]: (error_detected, error_info)"""
        if response.error is not None:
            return True, [response.error.code, response.error.message]
        if response.status == "incomplete":
            details = response.incomplete_details
            return True, ["incomplete_response", details.reason if details else "unknown"]
        if response.status != "completed":
            return True, [response.status, "La respuesta no terminó correctamente."]
        if not response.output:
            return True, ["empty_response", "La respuesta no contiene elementos de salida."]
        return False, []


    def get_calls(self, response: Response) -> list[ResponseFunctionToolCall]:
        """Extrae las llamadas a herramientas de la respuesta del modelo.
        Args:
            response (Response): Respuesta del modelo.
        Returns:
            list[ResponseFunctionToolCall]: Lista de llamadas a herramientas."""
        return [item for item in response.output if item.type == "function_call"]

    def classify_output(self, response: Response) -> str | None:
        """Clasifica la salida del modelo.
        Sin llamadas pendientes: finalizar, continuar o señalar una salida inesperada.
        Args:
            response (Response): Respuesta del modelo.
        Returns:
            str | None: Razón de detención si se alcanza, de lo contrario None."""
        messages = [item for item in response.output if item.type == "message"]
        if any(part.type == "refusal" for message in messages for part in message.content):
            return "refused"
        if any(message.phase == "final_answer" or (message.phase is None and message.content) for message in messages):
            return "completed"
        if messages and all(message.phase == "commentary" for message in messages):
            return None
        return "unexpected_output"

    def make_tool_call(self, call: ResponseFunctionToolCall, extra_handlers: dict | None = None) -> dict | list | str | bool:
        """Ejecutar una herramienta registrada con sus argumentos JSON.

        Las consultas de main_set requieren una sesión Ghidra ya abierta.
        Devuelve el resultado Python; agent_loop lo serializa para el modelo.
        """
        functions = {
            "evaluate_expression": aux_tools.evaluate_expression,
            "get_change_code": aux_tools.get_change_code,
            "list_dynamic_runs": aux_tools.list_dynamic_runs,
            "read_dynamic_output": aux_tools.read_dynamic_output,
            "search_dynamic_output": aux_tools.search_dynamic_output,
            "set_assessment_metrics": aux_tools.set_assessment_metrics,
            "get_binary_info": main_set.get_binary_info,
            "list_functions": main_set.list_functions,
            "get_function": main_set.get_function,
            "get_function_by_name": main_set.get_function_by_name,
            "search_functions_by_name": main_set.search_functions_by_name,
            "get_function_calls": main_set.get_function_calls,
            "get_references": main_set.get_references,
            "list_strings": main_set.list_strings,
            "search_strings": main_set.search_strings,
            "list_imports": main_set.list_imports,
            "get_disassembly": companion_set.get_disassembly,
            "read_data": companion_set.read_data,
            "read_memory": companion_set.read_memory,
            "list_memory_blocks": companion_set.list_memory_blocks,
            "list_data_items": companion_set.list_data_items,
            "list_exports": companion_set.list_exports,
            **(extra_handlers or {}),
        }
        if call.name not in functions:
            raise ValueError(f"Unknown function name: {call.name}")

        arguments = json.loads(call.arguments)
        return functions[call.name](**arguments)



    def agent_loop(
        self,
        prompt: str,
        instructions: str,
        tools: list[dict],
        max_iterations: int,
        initial_history: list[dict] | None = None,
        on_progress=lambda stage, msg: print(msg),
        tool_handlers: dict | None = None,
    ) -> dict:
        """Bucle principal del agente que genera respuestas, maneja llamadas a herramientas y registra el historial.
        Args:
            prompt (str): Mensaje inicial del usuario.
            instructions (str): Instrucciones para el modelo.
            tools (list[dict]): Esquemas de herramientas.
            max_iterations (int): Número máximo de iteraciones.
        Returns:
            dict: Historial de mensajes y resultados de herramientas (history),
                razón de finalización (stop_reason) y contador y límite de
                iteraciones (iterations).
        """

        full_history = list(initial_history) if initial_history else []
        full_history.append({"role": "user", "content": prompt})
        active_history = _slice_from_compaction(full_history)
        start_len = len(full_history)

        stop_reason: str | None = None
        last_usage: dict | None = None
        last_error: dict | list | None = None
        self.logs = []
        self.iterations["iterations"] = 0
        self.iterations["max_iterations"] = max_iterations

        while stop_reason is None:
            stop_reason = self.check_limits()

            if stop_reason is not None:
                break

            self.iterations["iterations"] += 1
            on_progress(3, f"Iteración {self.iterations['iterations']}/{max_iterations}: consultando a {self.model}...")
            try:
                response = self.generate(
                    list(active_history),
                    tools,
                    instructions=instructions,
                    on_progress=on_progress,
                )
            except (APIError, RuntimeError) as error:
                stop_reason = "api_error"
                # Los errores del SDK pueden incluir cuerpos HTTP con datos sensibles.
                error_info = {"type": type(error).__name__, "code": getattr(error, "code", None)}
                if getattr(error, "status_code", None) is not None:
                    error_info["status_code"] = error.status_code
                if isinstance(error, RuntimeError):
                    error_info["message"] = str(error)
                body = getattr(error, "body", None)
                if (
                    error_info["code"] == "context_length_exceeded"
                    or "context_length_exceeded" in str(error)
                    or (isinstance(body, dict) and body.get("code") == "context_length_exceeded")
                ):
                    error_info["reason"] = "context_length_exceeded"
                last_error = error_info
                self.logs.append({"error": error_info, "iterations": self.iterations.copy()})
                on_progress(3, f"Error de API ({error_info['type']}): {error_info.get('reason') or error_info.get('code') or error_info.get('message') or error_info.get('status_code') or 'sin detalle'}")
                break

            self.register_response(response)
            if getattr(response, "usage", None) is not None:
                last_usage = response.usage.model_dump(mode="json")

            error_detected, error_info = self.error_detected(response)
            if error_detected:
                stop_reason = "incomplete_response" if response.status == "incomplete" else "model_error"
                last_error = error_info
                self.logs.append({"error": error_info, "iterations": self.iterations.copy()})
                on_progress(3, f"Error del modelo ({stop_reason}): {error_info}")
                break

            full_history += response.output
            active_history = _slice_from_compaction(active_history + list(response.output))

            for item in response.output:
                if getattr(item, "type", None) == "message" and getattr(item, "phase", None) == "commentary":
                    text = "".join(
                        part.text for part in item.content if getattr(part, "type", None) == "output_text"
                    ).strip()
                    if text:
                        on_progress(3, f"Agente: {text}")

            calls = self.get_calls(response)

            if not calls:
                stop_reason = self.classify_output(response)
                if stop_reason is not None:
                    break
                continue

            for call in calls:
                on_progress(3, f"Tool call: {call.name}({call.arguments})")
                try:
                    result = self.make_tool_call(call, tool_handlers) if tool_handlers else self.make_tool_call(call)
                    if isinstance(result, dict):
                        result = {"call_result": "success", **result}
                    else:
                        result = {"call_result": "success", "result": result}
                    output = json.dumps(result)
                except Exception as error:
                    output = json.dumps({"call_result": "error", "message": str(error)})
                    self.logs.append({
                        "error": {"type": type(error).__name__, "message": str(error)},
                        "call_id": call.call_id,
                        "tool": call.name,
                        "iterations": self.iterations.copy(),
                    })

                tool_output_item = {
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": output,
                }
                full_history.append(tool_output_item)
                active_history.append(tool_output_item)

        serialized_history = [
            item if isinstance(item, dict) else
            item.model_dump(mode="json", by_alias=True, exclude_none=True)
            for item in full_history
        ]

        return {
            "history": serialized_history,
            "stop_reason": stop_reason,
            "iterations": self.iterations.copy(),
            "new_items": serialized_history[start_len:],
            "usage": last_usage,
            **({"error": last_error} if last_error is not None else {}),
        }


class APIKeyAdapter(ResponsesAdapter):
    def __init__(self, model):
        def credential():
            key = os.environ.get("OPENAI_API_KEY")
            if not key:
                raise ValueError("Configura OPENAI_API_KEY para usar --provider api-key.")
            return key
        super().__init__(model, credential, base_url=os.environ.get("OPENAI_BASE_URL"))


class ChatGPTAdapter(ResponsesAdapter):
    def __init__(self, model, session):
        super().__init__(model, session.access_token, base_url=DEFAULT_OPENAI_BASE_URL)


def create_adapter(provider, model, session=None):
    if provider == "api-key":
        return APIKeyAdapter(model)
    if provider == "chatgpt":
        if session is None:
            from ChatGPTAuth import ChatGPTSession
            session = ChatGPTSession()
        return ChatGPTAdapter(model, session)
    raise ValueError(f"Proveedor desconocido: {provider}")

