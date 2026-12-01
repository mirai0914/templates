#pragma once
#include <bits/stdc++.h>
#include <ext/pb_ds/assoc_container.hpp>
#include <ext/pb_ds/tree_policy.hpp>
#include <ext/pb_ds/hash_policy.hpp>
#include <ext/pb_ds/priority_queue.hpp>

using namespace std;
using namespace __gnu_pbds;

using ll = long long;

/**
 * PBDS (GCC 扩展库常用容器: 名次树 / 防卡哈希 / 可并配对堆)
 * 注意:
 *   1. order_of_key(x): 严格小于 x 的个数; find_by_order(k): 0-indexed 第 k 小迭代器
 *   2. 多重集严禁写 less_equal<T> (会导致 lower_bound/erase 异常), 存 array<T, 2>{val, ++uid}
 *   3. h1.join(h2): O(1) 合并可并堆, h2 会被置空; modify/erase 支持 point_iterator
 */

// 1. 平衡树 (Order Statistics Tree)
template <typename T>
using ordered_set = tree<
    T,
    null_type,
    less<T>,
    rb_tree_tag,
    tree_order_statistics_node_update
>;

// 2. 防卡哈希表 (gp_hash_table + splitmix64 运行期随机盐)
struct custom_hash {
    size_t operator()(uint64_t x) const {
        static const uint64_t R = chrono::steady_clock::now().time_since_epoch().count();
        x += R + 0x9e3779b97f4a7c15;
        x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9;
        x = (x ^ (x >> 27)) * 0x94d049bb133111eb;
        return x ^ (x >> 31);
    }
};

template <typename K, typename V>
using safe_map = gp_hash_table<K, V, custom_hash>;

template <typename K>
using safe_set = gp_hash_table<K, null_type, custom_hash>;

// 3. 可并配对堆 (默认大根堆)
template <typename T, typename Compare = less<T>>
using heap = __gnu_pbds::priority_queue<T, Compare, pairing_heap_tag>;

/*
基础用法示范:
    // 1. 平衡树 (默认元素去重且升序):
    ordered_set<int> tr;
    tr.insert(10); tr.insert(20); tr.insert(30);
    int rk = tr.order_of_key(20);          // 1 (严格小于 20 的元素个数; 求 1-indexed 排名需 +1)
    int val = *tr.find_by_order(0);        // 10 (0-indexed 第 0 小元素; 若越界返回 tr.end())
    auto it = tr.lower_bound(20);          // 第一个 >= 20 的迭代器
    if (it != tr.end()) tr.erase(it);      // 按迭代器删除

    //    若需允许重复元素 (Multiset): 存 {值, 唯一递增编号 uid} 代替 less_equal!
    //    ordered_set<array<ll, 2>> ms; int uid = 0;
    //    ms.insert({x, ++uid});                               // 插入
    //    auto p = ms.lower_bound({x, 0}); ms.erase(p);        // 只删一个值为 x 的元素
    //    int rk = ms.order_of_key({x, 0}) + 1;                // 1-indexed 排名
    //    ll kth = (*ms.find_by_order(k - 1))[0];              // 1-indexed 第 k 小值

    // 2. 防卡哈希表 (用法同 unordered_map, 但禁止调用 .count() —— gp_hash_table 没有该方法!):
    safe_map<ll, int> mp;
    mp[123456789LL] = 42;
    if (mp.find(123456789LL) != mp.end()) {
        int v = mp[123456789LL];
    }

    // 3. 可并配对堆 (默认大根堆; 想要小根堆写 heap<int, greater<int>>):
    heap<int> h1, h2;
    auto h_it = h1.push(10);               // push 返回可跟踪节点的迭代器
    h1.modify(h_it, 30);                   // O(log N) 原地修改堆内指定节点为 30 (可用于 Dijkstra 优化)
    h2.push(40);
    h1.join(h2);                           // O(1) 将 h2 并入 h1 (注意合并后 h2 自动变空!)
    int top_val = h1.top();                // 40; 可用 h1.erase(h_it) 任意删节点
*/
