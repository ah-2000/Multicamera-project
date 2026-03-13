'use client';

import { Search, Filter, FileDown, RefreshCw } from 'lucide-react';

interface Filters {
  person_name: string;
  start_date: string;
  end_date: string;
}

interface DateRangeFilterProps {
  filters: Filters;
  onFiltersChange: (filters: Filters) => void;
  onGenerate: () => void;
  onClear: () => void;
  onExportPDF?: () => void;
  loading?: boolean;
  hasData?: boolean;
}

export default function DateRangeFilter({
  filters,
  onFiltersChange,
  onGenerate,
  onClear,
  onExportPDF,
  loading,
  hasData,
}: DateRangeFilterProps) {
  return (
    <div className="bg-white rounded-lg shadow p-6">
      <div className="flex items-center gap-2 mb-4">
        <Filter className="w-4 h-4 text-gray-500" />
        <h3 className="text-sm font-semibold text-gray-700">Report Filters</h3>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div>
          <label className="block text-sm font-medium text-gray-700">Person Name</label>
          <input
            type="text"
            value={filters.person_name}
            onChange={(e) => onFiltersChange({ ...filters, person_name: e.target.value })}
            className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-black"
            placeholder="Leave empty for all persons"
          />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700">Start Date</label>
          <input
            type="date"
            value={filters.start_date}
            onChange={(e) => onFiltersChange({ ...filters, start_date: e.target.value })}
            className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-black"
          />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700">End Date</label>
          <input
            type="date"
            value={filters.end_date}
            onChange={(e) => onFiltersChange({ ...filters, end_date: e.target.value })}
            className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-primary-500 focus:border-primary-500 text-black"
          />
        </div>
      </div>
      <div className="mt-4 flex flex-wrap gap-3">
        <button
          onClick={onGenerate}
          disabled={loading}
          className="px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700 disabled:opacity-50 flex items-center gap-2"
        >
          {loading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
          Generate Report
        </button>
        <button
          onClick={onClear}
          className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
        >
          Clear Filters
        </button>
        {onExportPDF && (
          <button
            onClick={onExportPDF}
            disabled={!hasData}
            className="px-4 py-2 text-sm font-medium text-white bg-purple-600 rounded-lg hover:bg-purple-700 disabled:opacity-50 flex items-center gap-2"
          >
            <FileDown className="w-4 h-4" />
            Export PDF
          </button>
        )}
      </div>
    </div>
  );
}
