import type { JsonObject } from "../../bridge/contracts.ts";

export interface WorkerRequest {
  protocol: string;
  requestId: string;
  installationId: string;
  epoch: string;
  name: string;
  args: JsonObject;
  actor_id?: string;
}

/** Browser bootstrap inputs never enter the finite Python command protocol. */
export function toBackendRequest(request: WorkerRequest): WorkerRequest {
  return request.name === "initialize"
    ? { ...request, name: "snapshot", args: {} }
    : request;
}
