"use client";

import React, { useMemo, useState } from "react";
import {
  ColumnDef,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  SortingState,
  useReactTable,
} from "@tanstack/react-table";
import { ArrowUpDown, Download, Search } from "lucide-react";

export function DataTable<T extends Record<string, any>>({
  data,
  columns,
  pageSize = 12,
  searchPlaceholder = "Filter rows...",
  onRowClick,
  exportName,
}: {
  data: T[];
  columns: ColumnDef<T, any>[];
  pageSize?: number;
  searchPlaceholder?: string;
  onRowClick?: (row: T) => void;
  exportName?: string;
}) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const [globalFilter, setGlobalFilter] = useState("");

  const safeData = useMemo(() => data || [], [data]);
  const table = useReactTable({
    data: safeData,
    columns,
    state: { sorting, globalFilter },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize } },
  });

  const downloadCsv = () => {
    if (!safeData.length) return;
    const keys = Object.keys(safeData[0]);
    const csv = [
      keys.join(","),
      ...safeData.map((r) => keys.map((k) => JSON.stringify(r[k] ?? "")).join(",")),
    ].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${exportName || "aegis_export"}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="aegis-card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6D8196]/30 px-3 py-2">
        <div className="relative flex-1 max-w-xs">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-[#6D8196]" />
          <input
            value={globalFilter ?? ""}
            onChange={(e) => setGlobalFilter(e.target.value)}
            placeholder={searchPlaceholder}
            className="w-full rounded-md border border-[#6D8196]/45 bg-navy-950/60 py-1 pl-8 pr-2 text-xs focus:border-[#82C8E5] focus:outline-none"
          />
        </div>
        <div className="flex items-center gap-2 text-xs text-[#6D8196]">
          <span>{table.getFilteredRowModel().rows.length} rows</span>
          {exportName && (
            <button
              type="button"
              onClick={downloadCsv}
              className="inline-flex items-center gap-1 rounded border border-[#6D8196]/50 px-2 py-1 text-[11px] hover:border-[#82C8E5] hover:text-[#82C8E5]"
            >
              <Download className="h-3 w-3" /> CSV
            </button>
          )}
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-[#6D8196]/35 bg-[#0047AB]/10 text-[11px] uppercase tracking-wider text-[#0047AB] dark:bg-[#0047AB]/15 dark:text-[#82C8E5]">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((h) => (
                  <th
                    key={h.id}
                    onClick={h.column.getToggleSortingHandler()}
                    className="cursor-pointer select-none whitespace-nowrap px-3 py-2.5 font-semibold hover:underline"
                  >
                    <span className="inline-flex items-center gap-1">
                      {flexRender(h.column.columnDef.header, h.getContext())}
                      <ArrowUpDown className="h-3 w-3 opacity-50" />
                    </span>
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-[#6D8196]/20">
            {table.getRowModel().rows.length === 0 ? (
              <tr>
                <td colSpan={columns.length} className="px-4 py-8 text-center text-[#6D8196]">
                  No records match the current filter.
                </td>
              </tr>
            ) : (
              table.getRowModel().rows.map((row) => (
                <tr
                  key={row.id}
                  onClick={() => onRowClick?.(row.original)}
                  className={onRowClick ? "cursor-pointer hover:bg-[#82C8E5]/10" : "hover:bg-[#6D8196]/10"}
                >
                  {row.getVisibleCells().map((cell) => (
                    <td key={cell.id} className="whitespace-nowrap px-3 py-2">
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between border-t border-[#6D8196]/30 px-3 py-2 text-xs text-[#6D8196]">
        <span>
          Page {table.getState().pagination.pageIndex + 1} of {Math.max(1, table.getPageCount())}
        </span>
        <div className="flex gap-1.5">
          <button
            type="button"
            disabled={!table.getCanPreviousPage()}
            onClick={() => table.previousPage()}
            className="rounded border border-[#6D8196]/45/60 px-2 py-0.5 disabled:opacity-40"
          >
            Prev
          </button>
          <button
            type="button"
            disabled={!table.getCanNextPage()}
            onClick={() => table.nextPage()}
            className="rounded border border-[#6D8196]/45/60 px-2 py-0.5 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}

