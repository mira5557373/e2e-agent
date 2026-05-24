import type { TypedJobEvent } from "../api/events";

export interface TimelineNode {
  event: TypedJobEvent;
  children: TimelineNode[];
  depth: number;
  hasChildren: boolean;
}

export function buildTimelineTree(events: TypedJobEvent[]): TimelineNode[] {
  const nodeMap = new Map<string, TimelineNode>();
  const roots: TimelineNode[] = [];

  for (const event of events) {
    nodeMap.set(event.event_id, { event, children: [], depth: 0, hasChildren: false });
  }

  for (const event of events) {
    const node = nodeMap.get(event.event_id)!;
    if (event.parent_event_id && nodeMap.has(event.parent_event_id)) {
      const parent = nodeMap.get(event.parent_event_id)!;
      node.depth = parent.depth + 1;
      parent.children.push(node);
      parent.hasChildren = true;
    } else {
      roots.push(node);
    }
  }

  return roots;
}

export function flattenVisibleNodes(
  roots: TimelineNode[],
  expanded: Set<string>,
): TimelineNode[] {
  const result: TimelineNode[] = [];

  function walk(node: TimelineNode): void {
    result.push(node);
    if (expanded.has(node.event.event_id)) {
      for (const child of node.children) {
        walk(child);
      }
    }
  }

  for (const root of roots) {
    walk(root);
  }

  return result;
}

export function collectAllParentIds(roots: TimelineNode[]): string[] {
  const ids: string[] = [];

  function walk(node: TimelineNode): void {
    if (node.hasChildren) {
      ids.push(node.event.event_id);
      for (const child of node.children) {
        walk(child);
      }
    }
  }

  for (const root of roots) {
    walk(root);
  }

  return ids;
}
