/* Intrusive circular doubly linked list used for LRU order (front = most recently used). */
#ifndef KV_LRU_H
#define KV_LRU_H

typedef struct lru_node {
    struct lru_node *prev, *next;
} lru_node;

typedef struct lru_list {
    lru_node head;   /* sentinel */
} lru_list;

void lru_init(lru_list *l);
int lru_empty(const lru_list *l);
void lru_push_front(lru_list *l, lru_node *n);
void lru_remove(lru_node *n);
void lru_move_front(lru_list *l, lru_node *n);
lru_node *lru_back(lru_list *l);         /* least recently used, NULL if empty */
lru_node *lru_prev(lru_list *l, lru_node *n);  /* towards the front, NULL at the front */

#endif
