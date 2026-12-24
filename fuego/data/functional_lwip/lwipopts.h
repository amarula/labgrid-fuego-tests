#ifndef LWIP_FUNC_TESTS_LWIPOPTS_H
#define LWIP_FUNC_TESTS_LWIPOPTS_H

#define NO_SYS                          0
#define SYS_LIGHTWEIGHT_PROT            0

#define LWIP_IPV4                       1
#define LWIP_IPV6                       0
#define LWIP_UDP                        1
#define LWIP_TCP                        1
#define LWIP_RAW                        1
#define LWIP_ICMP                       1
#define LWIP_IGMP                       1

#define LWIP_DHCP                       0
#define LWIP_AUTOIP                     0
#define LWIP_DNS                        0

#define LWIP_SNMP                       1
#define MIB2_STATS                      1
#define LWIP_SNMP_V3                    0
#define SNMP_TRAP_DESTINATIONS          1

#define LWIP_MDNS_RESPONDER             1
#define LWIP_NUM_NETIF_CLIENT_DATA      1

#define LWIP_HAVE_LOOPIF                1
#define LWIP_NETCONN                    1
#define LWIP_SOCKET                     0
#define LWIP_STATS                      1

#define MEM_ALIGNMENT                   4
#define MEM_SIZE                        (4 * 1024 * 1024)
#define MEMP_NUM_PBUF                   64
#define MEMP_NUM_UDP_PCB                16
#define MEMP_NUM_TCP_PCB                16
#define MEMP_NUM_TCP_PCB_LISTEN         16
#define MEMP_NUM_TCP_SEG                64
#define PBUF_POOL_SIZE                  64
#define MEMP_NUM_NETBUF                 16
#define MEMP_NUM_NETCONN                16
#define TCP_LISTEN_BACKLOG              1
#define LWIP_TIMEVAL_PRIVATE            0
#define TFTP_MAX_MODE_LEN               10

#endif /* LWIP_FUNC_TESTS_LWIPOPTS_H */
