import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { DollarSign, Package, ShoppingBag, Users } from 'lucide-react';

const API_URL = process.env.REACT_APP_BACKEND_URL + '/api';

const Dashboard = () => {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchStats();
  }, []);

  const fetchStats = async () => {
    try {
      const token = localStorage.getItem('token');
      const response = await axios.get(`${API_URL}/admin/stats`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      setStats(response.data);
    } catch (error) {
      console.error('Failed to fetch stats:', error);
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return <div className="text-center py-8">Loading...</div>;
  }

  const statCards = [
    {
      title: 'Total Revenue',
      value: `${stats?.total_revenue || 0} ₺`,
      icon: DollarSign,
      color: 'bg-green-500'
    },
    {
      title: 'Total Orders',
      value: stats?.total_orders || 0,
      icon: ShoppingBag,
      color: 'bg-blue-500'
    },
    {
      title: 'Total Products',
      value: stats?.total_products || 0,
      icon: Package,
      color: 'bg-purple-500'
    },
    {
      title: 'Total Users',
      value: stats?.total_users || 0,
      icon: Users,
      color: 'bg-orange-500'
    },
  ];

  return (
    <div data-testid="admin-dashboard">
      <h1 className="text-3xl font-bold mb-8">Dashboard</h1>
      
      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
        {statCards.map((stat, index) => {
          const Icon = stat.icon;
          return (
            <div key={index} className="bg-white rounded-lg shadow p-6">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-gray-600 mb-1">{stat.title}</p>
                  <p className="text-2xl font-bold" data-testid={`stat-${stat.title.toLowerCase().replace(' ', '-')}`}>
                    {stat.value}
                  </p>
                </div>
                <div className={`${stat.color} p-3 rounded-lg`}>
                  <Icon className="w-6 h-6 text-white" />
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Orders by Status */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-lg shadow p-6">
          <h2 className="text-xl font-bold mb-4">Orders by Status</h2>
          <div className="space-y-3">
            {Object.entries(stats?.orders_by_status || {}).map(([status, count]) => (
              <div key={status} className="flex justify-between items-center">
                <span className="capitalize font-medium">{status}</span>
                <span className="bg-gray-100 px-3 py-1 rounded-full font-semibold">{count}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Sales by Day */}
        <div className="bg-white rounded-lg shadow p-6">
          <h2 className="text-xl font-bold mb-4">Recent Sales (Last 7 Days)</h2>
          <div className="space-y-3">
            {Object.entries(stats?.sales_by_day || {}).length === 0 ? (
              <p className="text-gray-500 text-center py-4">No sales data available</p>
            ) : (
              Object.entries(stats?.sales_by_day || {})
                .sort(([a], [b]) => b.localeCompare(a))
                .slice(0, 7)
                .map(([date, amount]) => (
                  <div key={date} className="flex justify-between items-center">
                    <span className="text-sm">{new Date(date).toLocaleDateString()}</span>
                    <span className="font-semibold">{amount.toFixed(2)} ₺</span>
                  </div>
                ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default Dashboard;
