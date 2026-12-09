"use client";

import React from "react";
import { Background, Controls, Edge, MiniMap, Node, ReactFlow } from "@xyflow/react";

export function FlowDiagram({
  nodes,
  edges,
  height = 340,
  onNodeClick,
}: {
  nodes: Node[];
  edges: Edge[];
  height?: number;
  onNodeClick?: (node: Node) => void;
}) {
  return (
    <div style={{ height }} className="aegis-card overflow-hidden">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        colorMode="dark"
        onNodeClick={(_, n) => onNodeClick?.(n)}
        proOptions={{ hideAttribution: true }}
      >
        <Background gap={16} size={1} />
        <Controls />
        <MiniMap pannable zoomable />
      </ReactFlow>
    </div>
  );
}

